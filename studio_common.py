# -*- coding: utf-8 -*-
"""
Módulo comum do MW2 Translation Studio: imports, caminhos, log de erros, dicionário e utilitários.

MW2 (2009) Translation Studio v11.0 Master Edition
(All-in-One: .STR + .CSV + Builder .EXE + Org. JSON + LQA + Auto-Clean OAT) — por Caikera
"""
import os
import re
import io
import csv
import sys
import html
import json
import hashlib
import time
import random
import shutil
import zipfile
import logging
import tempfile
import traceback
import threading
import struct
import subprocess
import urllib.request
import urllib.parse
import urllib.error
import ssl
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk, filedialog, messagebox


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = get_app_dir()
try:
    os.chdir(APP_DIR)
except Exception:
    pass

CRASH_LOG_PATH = os.path.join(APP_DIR, "studio_crash_report.log")
logging.basicConfig(
    filename=CRASH_LOG_PATH,
    level=logging.ERROR,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding="utf-8"
)


def log_unhandled_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logging.error("Exceção não tratada no Studio v11:", exc_info=(exc_type, exc_value, exc_traceback))


sys.excepthook = log_unhandled_exception


def log_unhandled_thread_exception(args):
    """Erros não tratados em threads (lotes, extração, compilação...) também vão para o log de falhas.
    Antes eles sumiam: o sys.excepthook só vale para a thread principal."""
    if args.exc_type is SystemExit:
        return
    logging.error(
        f"Exceção não tratada na thread '{getattr(args.thread, 'name', '?')}':",
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback)
    )


threading.excepthook = log_unhandled_thread_exception

try:
    from PIL import Image, ImageTk, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    from deep_translator import GoogleTranslator
    HAS_DEEP_TRANSLATOR = True
except ImportError:
    HAS_DEEP_TRANSLATOR = False

try:
    from mw2_dicionario import (
        PROTECTED_GLOSSARY,
        COMBO_TOKEN_RE,
        EXACT_MILITARY_UTTERANCES,
        PRE_TRANSLATION_SUBS,
        POST_REPAIR_EXACT_VALUES,
        POST_REPAIR_REGEXES,
        DEEP_KEY_OVERRIDES,
        USER_AGENTS,
        NAME_KEY_PREFIXES,
        MW2_NAME_TRANSLATIONS,
        MW2_REVIEWED_KEY_TRANSLATIONS,
    )
except ImportError as e:
    # (antes havia um segundo import do mw3_dicionario.py, que não tem as tabelas do MW2)
    logging.error(f"Falha ao importar mw2_dicionario.py: {e}")
    raise RuntimeError(
        "O arquivo 'mw2_dicionario.py' não foi encontrado na pasta do projeto!\n"
        "Certifique-se de que 'mw2_dicionario.py' está na mesma pasta antes de executar."
    ) from e

PAYLOAD_FILENAME = "mw2_ptbr_payload.dat"

# --- Versão do jogo: 32 bits (2009) ou 64 bits (atualização da Steam / Microsoft Store) ---
# A atualização trocou o iw4sp.exe por um executável de 64 bits e regravou os .ff com ponteiros de 8 bytes.
# O cabeçalho do .ff é o mesmo, mas o OAT trata cada versão como um jogo: IW4 (32 bits) e IW4MS (64 bits,
# precisa do OAT de 64 bits). As chaves dos textos também podem ter mudado.
GAME_SP_EXE = "iw4sp.exe"
OAT_ZONE_GAME_TAGS = {"32bit": "IW4", "64bit": "IW4MS"}   # linha ">game,XXX" do .zone, por arquitetura
OAT_DUMP_GAME_DIRNAMES = ("iw4", "iw4ms", "iw5")          # subpastas de zone_dump que o Unlinker usa
GAME_ARCH_LABELS = {"32bit": "32 bits", "64bit": "64 bits"}


def detect_pe_arch(exe_path):
    """Arquitetura de um .exe do Windows: "32bit", "64bit", "other" ou None (não existe / não é um .exe)."""
    try:
        with open(exe_path, "rb") as f:
            if f.read(2) != b"MZ":
                return None
            f.seek(0x3C)
            pe_offset = struct.unpack("<I", f.read(4))[0]
            f.seek(pe_offset)
            if f.read(4) != b"PE\x00\x00":
                return None
            machine = struct.unpack("<H", f.read(2))[0]
    except (OSError, struct.error):
        return None
    return {0x014C: "32bit", 0x8664: "64bit"}.get(machine, "other")


def game_dir_arch(game_dir):
    """Arquitetura do jogo na pasta (pelo iw4sp.exe): "32bit", "64bit" ou None se não der para saber."""
    if not game_dir:
        return None
    arch = detect_pe_arch(os.path.join(game_dir, GAME_SP_EXE))
    return arch if arch in OAT_ZONE_GAME_TAGS else None


def expected_zone_game_tag(game_dir):
    """Jogo que o .zone precisa declarar para esta pasta do jogo (IW4 ou IW4MS), ou None se não der para saber."""
    arch = game_dir_arch(game_dir)
    return OAT_ZONE_GAME_TAGS.get(arch) if arch else None


def zone_file_game(path):
    """Jogo declarado no .zone (linha '>game,IW4'), em maiúsculas, ou None se não houver."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for _ in range(40):
                line = f.readline()
                if not line:
                    break
                m = re.match(r"\s*>\s*game\s*,\s*(\w+)", line, flags=re.IGNORECASE)
                if m:
                    return m.group(1).upper()
    except OSError:
        pass
    return None


def zone_file_matches_game(path, game_dir):
    """O .zone é da mesma versão do jogo da pasta (32 ou 64 bits). Um .zone e os .str extraídos da outra versão
    não servem: as chaves podem ter mudado e o Linker montaria o .ff errado. Sem como saber a versão, aceita."""
    expected = expected_zone_game_tag(game_dir)
    if not expected:
        return True
    found = zone_file_game(path)
    return found is None or found == expected


def find_other_version_game_dir(game_dir):
    """Procura, ao lado da pasta do jogo, outra instalação do MW2 com a versão que falta (32 x 64 bits).
    Ex.: "...\\common\\Call of Duty Modern Warfare 2" e "...\\common\\Call of Duty Modern Warfare 2 32bit"."""
    arch = game_dir_arch(game_dir)
    if not arch:
        return None
    parent = os.path.dirname(os.path.abspath(game_dir))
    try:
        names = sorted(os.listdir(parent))
    except OSError:
        return None
    for name in names:
        cand = os.path.join(parent, name)
        if (os.path.isdir(os.path.join(cand, "zone", "english"))
                and game_dir_arch(cand) not in (None, arch)):
            return cand
    return None


# --- OAT próprio do Studio ---
# Cada Studio (MW1, MW2, MW3) usa o SEU OAT, numa pasta "OAT" ao lado do executável. Com um OAT só para os três,
# a pasta OAT\zone_raw era compartilhada e um Studio pegava o .zone de outro jogo com o mesmo nome de .ff.
OAT_DIRNAME = "OAT"
OAT_README_TEXT = """PASTA DO OAT (OpenAssetTools) DESTE STUDIO
==========================================

Copie para esta pasta TODO o conteúdo do OpenAssetTools:
  Linker.exe, Unlinker.exe, ImageConverter.exe, as .dll (se houver) e a pasta raw\\

Para o MW2 de 64 bits (atualização da Steam / Microsoft Store) use o OAT de 64 bits:
ele abre os .ff de 32 e de 64 bits. O OAT de 32 bits só abre os .ff da versão de 32 bits.

O Studio usa sempre o OAT desta pasta. Cada Studio (MW1, MW2, MW3) tem a sua própria
pasta OAT: assim um não mexe nos arquivos de trabalho do outro (zone_raw, zone_dump),
que o Studio cria aqui dentro.

Depois de copiar, clique em "Verificar" ao lado de "Pasta do OAT" no Studio.
"""


def local_oat_dir(base_dir):
    return os.path.join(base_dir, OAT_DIRNAME)


def ensure_local_oat_folder(base_dir):
    """Cria a pasta OAT ao lado do Studio (com o LEIA-ME) se ainda não existir. Devolve o caminho."""
    root = local_oat_dir(base_dir)
    try:
        os.makedirs(root, exist_ok=True)
        readme = os.path.join(root, "LEIA-ME.txt")
        if not os.path.isfile(readme):
            with open(readme, "w", encoding="utf-8") as f:
                f.write(OAT_README_TEXT)
    except OSError as e:
        logging.error(f"Não foi possível criar a pasta '{root}': {e}")
    return root


def oat_is_installed(oat_path):
    return bool(oat_path) and all(os.path.isfile(os.path.join(oat_path, exe)) for exe in ("Linker.exe", "Unlinker.exe"))


def oat_cannot_open_game(oat_path, game_dir):
    """O OAT de 32 bits não abre os .ff do jogo de 64 bits. Devolve o motivo, ou "" se está tudo certo."""
    if game_dir_arch(game_dir) == "64bit" and detect_pe_arch(os.path.join(oat_path, "Unlinker.exe")) == "32bit":
        return "o MW2 desta pasta é de 64 bits e o OAT copiado é o de 32 bits"
    return ""

# Pasta do projeto com arquivos que o instalador copia para o jogo NO MESMO CAMINHO relativo.
# Ex.: extras_instalador\main\video\legal.bik  ->  <pasta do jogo>\main\video\legal.bik
EXTRAS_DIRNAME = "extras_instalador"
EXTRAS_ARCHIVE_PREFIX = "__extras__/"
# Formatos já comprimidos: vão no pacote sem recompressão (mais rápido, mesmo tamanho)
STORED_EXTENSIONS = (".bik", ".mp3", ".ogg", ".wav", ".jpg", ".jpeg", ".png", ".zip", ".rar", ".7z", ".ff")


EXTRAS_README_TEXT = """PASTA DE ARQUIVOS EXTRAS DO INSTALADOR
======================================

Tudo o que estiver dentro desta pasta vai junto no pacote do instalador (.DAT)
e é instalado na pasta do jogo NO MESMO CAMINHO.

Exemplo:
  extras_instalador\\main\\video\\legal.bik  ->  <pasta do jogo>\\main\\video\\legal.bik

Na instalação, o arquivo original do jogo (se existir) é guardado em
  <mesma pasta>\\_backup_original_mw2_ptbr\\
e volta para o lugar ao usar "Restaurar Idioma Inglês Original".

Depois de adicionar ou trocar arquivos aqui, clique em
"Atualizar Pacote .DAT" (Aba 3) e gere o instalador de novo.
(Este arquivo LEIA-ME.txt não é instalado.)
"""


def ensure_installer_extras_folder(base_dir):
    """Cria extras_instalador\\main\\video\\ e o LEIA-ME.txt ao lado do Studio, se ainda não existirem.

    O Studio compilado (.exe) trabalha na pasta onde o .exe está; sem isto, numa pasta nova a
    pasta de extras não existia e o pacote era gerado sem o vídeo. Devolve o caminho da pasta."""
    root = os.path.join(base_dir, EXTRAS_DIRNAME)
    try:
        os.makedirs(os.path.join(root, "main", "video"), exist_ok=True)
        readme = os.path.join(root, "LEIA-ME.txt")
        if not os.path.isfile(readme):
            with open(readme, "w", encoding="utf-8") as f:
                f.write(EXTRAS_README_TEXT)
    except OSError as e:
        logging.error(f"Não foi possível criar a pasta '{root}': {e}")
    return root


def collect_installer_extras(base_dir):
    """Lista [(caminho_no_disco, caminho_relativo_ao_jogo_com_barras)] da pasta extras_instalador."""
    root = os.path.join(base_dir, EXTRAS_DIRNAME)
    found = []
    if not os.path.isdir(root):
        return found
    for cur, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for fn in sorted(files):
            if fn.startswith(".") or fn.lower() in ("leia-me.txt", "readme.txt", "desktop.ini", "thumbs.db"):
                continue
            full = os.path.join(cur, fn)
            rel = os.path.relpath(full, root).replace("\\", "/")
            found.append((full, rel))
    return found


INSTALLER_TEMPLATE_FILENAME = "installer_template.py"


def load_installer_template():
    """Lê o código-fonte do instalador standalone (installer_template.py) como texto.

    O arquivo é Python válido (pode ser verificado por linters); os marcadores __NOME__ são
    substituídos pelo Studio antes de gerar o instalador."""
    candidates = [
        os.path.join(getattr(sys, "_MEIPASS", ""), INSTALLER_TEMPLATE_FILENAME),
        os.path.join(APP_DIR, INSTALLER_TEMPLATE_FILENAME),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), INSTALLER_TEMPLATE_FILENAME),
    ]
    for p in candidates:
        if p and os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
    raise FileNotFoundError(
        f"O modelo do instalador '{INSTALLER_TEMPLATE_FILENAME}' não foi encontrado na pasta do Studio."
    )


def normalize_dashes(text):
    """Converte travessões Unicode em hífen ASCII (a fonte do jogo não tem travessão)."""
    if not text:
        return text
    t = text
    t = re.sub(r'^[—–―‒−]\s*', '- ', t)
    t = re.sub(r'(?<=\\n)[—–―‒−]\s*', '- ', t)
    t = re.sub(r'(?<=\n)[—–―‒−]\s*', '- ', t)
    t = re.sub(r'(\^[0-9])\s*[—–―‒−]\s*', r'\1- ', t)
    t = re.sub(r'(?<=\S)\s*[—–―‒−]\s+(?=\S)', ' - ', t)
    t = re.sub(r'(?<=\S)\s+[—–―‒−]\s*(?=\S)', ' - ', t)
    t = re.sub(r'([A-Za-zÀ-ÿ])[—–―‒−]([A-Za-zÀ-ÿ])', r'\1 - \2', t)
    t = t.replace("—", "-").replace("–", "-").replace("―", "-").replace("‒", "-").replace("−", "-")
    return t


# =============================================================================
# LEITURA DE ARQUIVOS .STR COM VÁRIOS IDIOMAS (MW2CR / StringEd)
# =============================================================================
_STR_BLOCK_RE = re.compile(
    r'REFERENCE[ \t]+([^\r\n]+)((?:\r?\n[ \t]*LANG_[A-Z_]+[ \t]+"(?:[^"\\]|\\.)*")+)'
)
_STR_LANG_RE = re.compile(r'LANG_([A-Z_]+)[ \t]+"((?:[^"\\]|\\.)*)"')
PORTUGUESE_LANG_KEYS = ("PORTUGUESE", "BRAZILIAN_PORTUGUESE", "BRAZILIAN", "PORTUGUESE_BR", "PTBR")


def read_text_any_encoding(path):
    """Lê texto tentando UTF-8 (estrito) e depois windows-1252."""
    for enc in ("utf-8-sig", "windows-1252"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(path, "r", encoding="windows-1252", errors="replace") as f:
        return f.read()


def parse_multilang_str_file(path):
    """Lê um .str/.txt no formato StringEd e devolve {REFERENCE: {"ENGLISH": "...", "PORTUGUESE": "..."}}.

    Aceita blocos com um ou vários idiomas (LANG_ENGLISH, LANG_PORTUGUESE...). A primeira ocorrência vence."""
    content = read_text_any_encoding(path)
    out = {}
    for ref_raw, langs_blob in _STR_BLOCK_RE.findall(content):
        ref_id = ref_raw.strip()
        if not ref_id or ref_id in out:
            continue
        langs = {}
        for lang, text in _STR_LANG_RE.findall(langs_blob):
            langs.setdefault(lang.upper(), text)
        out[ref_id] = langs
    return out


def pick_portuguese(langs):
    """Texto em português de um bloco multi-idioma. Nunca devolve o inglês por engano."""
    for k in PORTUGUESE_LANG_KEYS:
        if langs.get(k):
            return langs[k]
    others = [v for k, v in langs.items() if k != "ENGLISH" and v]
    return others[0] if len(others) == 1 else None


def pick_english(langs):
    return langs.get("ENGLISH")


# =============================================================================
# TOKENS DO CALL OF DUTY E VALIDAÇÕES DE TEXTO
# =============================================================================
COD_TOKEN_RE = re.compile(r'\[\{[^\}]+\}\]|&&\d+|%[0-9.\-$]*[sdiuf]|\^\d')


def cod_tokens(text):
    return COD_TOKEN_RE.findall(text or "")


def token_kind(tok):
    if tok.startswith("[{"):
        return "botao"
    if tok.startswith("&&"):
        return "param"
    if tok.startswith("%"):
        return "formato"
    return "cor"


def auto_fix_tokens(en_text, pt_text):
    """Ajusta os códigos do texto em PT para os códigos do inglês do MW2 2009.

    Quando o CR usa outros códigos (ex.: outro nome de botão), troca na mesma ordem desde que a
    quantidade por tipo (botão, parâmetro, formato, cor) seja igual.
    Devolve (texto_ajustado, ok, observacao)."""
    en_toks = cod_tokens(en_text)
    pt_toks = cod_tokens(pt_text)
    if sorted(en_toks) == sorted(pt_toks):
        return pt_text, True, ""

    fixed = pt_text
    changed = []
    for kind in ("botao", "param", "formato", "cor"):
        en_k = [t for t in en_toks if token_kind(t) == kind]
        pt_k = [t for t in pt_toks if token_kind(t) == kind]
        if sorted(en_k) == sorted(pt_k) or len(en_k) != len(pt_k) or not en_k:
            continue
        # substitui cada ocorrência na ordem em que aparece no texto PT
        it = iter(en_k)
        pattern = re.compile("|".join(re.escape(t) for t in sorted(set(pt_k), key=len, reverse=True)))
        fixed = pattern.sub(lambda m: next(it, m.group(0)), fixed)
        changed.append(kind)

    ok = sorted(cod_tokens(fixed)) == sorted(en_toks)
    missing = [t for t in set(en_toks) if t not in fixed]
    if ok:
        note = "códigos ajustados para o 2009 (" + ", ".join(changed) + ")" if changed else ""
    else:
        note = "códigos divergentes" + (f": faltam {', '.join(sorted(missing))}" if missing else "")
    return fixed, ok, note


# Códigos de ícone de botão do MW2 Campaign Remastered (caracteres de controle 0x01-0x1F, ex.: 0x11 = analógico
# direito). O MW2 2009 não tem esses ícones: no jogo eles aparecem como caractere inválido.
CR_BUTTON_GLYPH_RE = re.compile(r'[\x01-\x08\x0b\x0c\x0e-\x1f]')


def cr_button_glyphs(text):
    return sorted(set(CR_BUTTON_GLYPH_RE.findall(text or "")))


def glyph_names(glyphs):
    return ", ".join(f"U+{ord(g):04X}" for g in glyphs)


def visible_glyphs(text):
    """Mostra os códigos de ícone do CR de forma legível (ex.: '⟦U+0011⟧')."""
    return CR_BUTTON_GLYPH_RE.sub(lambda m: f"⟦U+{ord(m.group(0)):04X}⟧", text or "")


_UPPER_PROTECT_RE = re.compile(COD_TOKEN_RE.pattern + r'|\\n|\\"')


def upper_preserving_tokens(text):
    """MAIÚSCULAS sem alterar códigos do jogo ([{+activate}], ^7, &&1, %s, \\n)."""
    out, last = [], 0
    for m in _UPPER_PROTECT_RE.finditer(text or ""):
        out.append(text[last:m.start()].upper())
        out.append(m.group(0))
        last = m.end()
    out.append((text or "")[last:].upper())
    return "".join(out)


def cp1252_unsupported_chars(text):
    """Caracteres que não existem no windows-1252 (o jogo os mostraria como '?')."""
    bad = set()
    for ch in text or "":
        try:
            ch.encode("windows-1252")
        except UnicodeEncodeError:
            bad.add(ch)
    return sorted(bad)


# =============================================================================
# CAMPANHA x MULTIPLAYER
# =============================================================================
def is_singleplayer_ff(name):
    """True se o .FF é da campanha (inclui Special Ops, so_*). O multiplayer não é traduzido: mapas mp_*
    (e os mp_*_load) e tudo que termina em _mp (common_mp, ui_mp, localized_*_mp, dlc1_ui_mp, patch_mp...).
    Aceita o nome com ou sem ".ff". É a mesma regra em todo lugar que lista .FF: Aba 1, compilação, pacote,
    porte, Sanity Check, Localizar e Substituir, LQA e relatório."""
    base = os.path.basename(name or "").lower()
    if base.endswith(".ff"):
        base = base[:-3]
    if not base:
        return False
    if base.startswith("mp_") or base.endswith("_mp") or base.startswith("patch_mp"):
        return False
    if "_mp_" in base and not base.startswith(("so_", "patch_so_")):
        return False
    if re.match(r"^patch\d+$", base):
        return False
    return True


# =============================================================================
# TEXTO DO MW2CR QUE PODE NÃO SER O DO MW2 2009 (MESMA CHAVE, OUTRO CONTEÚDO)
# =============================================================================
# O Remastered roda em outro motor e pode ter herdado textos de outros jogos em chaves que também existem no 2009,
# ou ter mudado o texto da chave. Estes sinais marcam a linha para revisão em vez de aplicá-la direto.
OTHER_GAME_NAME_RE = re.compile(r"Advanced Warfare|Infinite Warfare|Black Ops|\bGhosts\b|Remaster", re.IGNORECASE)
_SPEAKER_PREFIX_RE = re.compile(r"^\s*(?:\^\d)?[^\^:\n]{1,40}:\s*\^\d\s*")


def _text_body(text):
    """Texto sem o nome de quem fala ("^2Price: ^7"), sem códigos do jogo e com espaços normalizados."""
    t = _SPEAKER_PREFIX_RE.sub("", text or "")
    t = COD_TOKEN_RE.sub("", t).replace("\\n", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", t).strip()


def cr_text_mismatch(en_text, pt_text):
    """Motivo para desconfiar que a tradução do MW2CR não corresponde ao inglês do MW2 2009, ou None.

    O texto sempre começa com 'verifique:' (o porte usa isso para deixar a linha desmarcada)."""
    if not en_text or not pt_text:
        return None
    m = OTHER_GAME_NAME_RE.search(pt_text)
    if m and not OTHER_GAME_NAME_RE.search(en_text):
        return f"verifique: cita outro jogo ({m.group(0)})"
    a, b = len(_text_body(en_text)), len(_text_body(pt_text))
    if a and ((b > 2.0 * a and b - a > 15) or (b < 0.5 * a and a - b > 15)):
        return f"verifique: tamanho muito diferente do inglês do 2009 ({a} → {b} letras)"
    return None


# Linha para testar no jogo se a fonte do MW2 2009 exibe todos os acentos do PT-BR
PTBR_GLYPH_TEST_LINE = "Ação ÇÃÕ ç ã õ â ê ô à á é í ó ú ü Á É Í Ó Ú Â Ê Ô À Ü ª º « » ¿ ¡ … ° ²"
