# -*- coding: utf-8 -*-
"""Extração (Unlinker), geração de .str/.zone, compilação (Linker) e pacote .DAT."""
from studio_common import *  # noqa: F401,F403


class BuildMixin:
    # =========================================================================
    # PASSO 1: DESCOMPACTAR .FF, SALVAR .STR E LIMPAR LIXO DO OAT NA HORA
    # =========================================================================
    def _clean_zone_content(self, raw_zone_text, required_str_files=None, is_common=False):
        lines = raw_zone_text.splitlines(keepends=True)
        clean = []
        for ln in lines:
            stripped = ln.strip()
            if re.match(r'^\s*localize\s*,\s*patch\d+\s*$', stripped, flags=re.IGNORECASE):
                continue
            if re.match(r'^\s*rawfile\s*,\s*video/subtitles\.csv\s*$', stripped, flags=re.IGNORECASE):
                continue
            if not is_common and re.match(r'^\s*stringtable\s*,\s*video/subtitles\.csv\s*$', stripped, flags=re.IGNORECASE):
                continue
            clean.append(ln)

        clean = self._move_leading_menulists_to_end(clean)
        joined = "".join(clean)

        if required_str_files:
            for sf in required_str_files:
                s_base = os.path.splitext(sf)[0]
                if not re.search(rf'^\s*localize\s*,\s*{re.escape(s_base)}\s*$', joined, flags=re.MULTILINE | re.IGNORECASE):
                    if not joined.endswith("\n"):
                        joined += "\n"
                    joined += f"localize,{s_base}\n"

        if is_common:
            if not re.search(r'^\s*stringtable\s*,\s*video/subtitles\.csv\s*$', joined, flags=re.MULTILINE | re.IGNORECASE):
                if not joined.endswith("\n"):
                    joined += "\n"
                joined += "stringtable,video/subtitles.csv\n"

        return joined

    @staticmethod
    def _move_leading_menulists_to_end(lines):
        """O Unlinker do OAT (fork) usado até 29/11/2026 listava os 'menulist' logo no início do .zone, antes de
        todos os outros assets. Recompilado assim, o .FF carrega os menus (e as referências que eles criam) antes
        do material '$default', e o MW2 de 64 bits fechava ao abrir com "Could not load default asset '$default'
        for asset type 'material'". Os .zone extraídos com aquele Unlinker ficam no cache do Studio: aqui os
        menulist do início vão para o fim, depois de tudo de que os menus dependem."""
        asset_re = re.compile(r"^\s*(\w+)\s*,")
        leading_menulists, first_other = [], None
        for i, ln in enumerate(lines):
            m = asset_re.match(ln)
            if not m:
                continue
            kind = m.group(1).lower()
            if kind == "menulist":
                leading_menulists.append(i)
            elif kind != "localize":
                first_other = i
                break
        if not leading_menulists or first_other is None:
            return lines
        moved_idx = set(leading_menulists)
        moved = [lines[i] for i in leading_menulists]
        rest = [ln for i, ln in enumerate(lines) if i not in moved_idx]
        if rest and not rest[-1].endswith("\n"):
            rest[-1] += "\n"
        return rest + [ln if ln.endswith("\n") else ln + "\n" for ln in moved]

    def _translated_game_ff_reason(self, ff_name, game_path):
        """Motivo pelo qual o .FF do jogo NÃO é o original em inglês (ou None se parece original).

        Extrair um .FF já traduzido grava o português como se fosse o inglês (LANG_ENGLISH) nos .str de
        'translation/exported/str'. Isso estragaria o inglês usado na restauração do instalador (str_en),
        no porte do MW2CR e na tradução automática."""
        zone_dir = os.path.join(game_path, "zone", "english")
        if os.path.isfile(os.path.join(zone_dir, "mw2_traducao_status.json")):
            return "a tradução está instalada no seu jogo (arquivo mw2_traducao_status.json em zone\\english)"
        game_ff = os.path.join(zone_dir, f"{ff_name}.ff")
        recompiled = os.path.join(self.recompiled_dir, f"{ff_name}.ff")
        try:
            if (os.path.isfile(game_ff) and os.path.isfile(recompiled)
                    and os.path.getsize(game_ff) == os.path.getsize(recompiled)
                    and self._sha1_of_file(game_ff) == self._sha1_of_file(recompiled)):
                return f"o '{ff_name}.ff' do jogo é a versão traduzida copiada de 'FF_Recompilados'"
        except OSError:
            pass
        return None

    def _oat_setup_problem(self, game_path, oat_path):
        """Motivo para não rodar o OAT (mensagem para o usuário), ou "" se está tudo certo."""
        if not os.path.isdir(game_path) or not oat_is_installed(oat_path):
            return ("Verifique se a pasta do MW2 está correta e se o OAT (Unlinker.exe e Linker.exe) foi copiado "
                    f"para a pasta OAT deste Studio:\n\n{self.local_oat_dir}")
        problem = oat_cannot_open_game(oat_path, game_path)
        if problem:
            return (f"O OAT não consegue abrir os .FF deste jogo: {problem}.\n\n"
                    f"Copie o OAT de 64 bits para a pasta OAT deste Studio:\n\n{self.local_oat_dir}")
        return ""

    def _ff_cache_from_other_game_version(self, ff_name, game_path, oat_path):
        """Os textos/.zone já extraídos deste .FF vieram da outra versão do jogo (32 x 64 bits)? Devolve o jogo
        declarado nesse .zone (ex.: "IW4"), ou None. Nesse caso o .FF precisa ser descompactado de novo: as
        chaves podem ter mudado e compilar com o .str antigo deixaria as falas novas de fora do .FF."""
        for zone_path in (
            os.path.join(self.extracted_zone_dir, f"{ff_name}.zone"),
            os.path.join(oat_path, "zone_raw", ff_name, "zone_source", f"{ff_name}.zone"),
        ):
            if os.path.isfile(zone_path) and not zone_file_matches_game(zone_path, game_path):
                return zone_file_game(zone_path)
        return None

    def _unlink_ff_to_zone_raw_and_cache(self, ff_name, game_path, oat_path, overwrite_str=False):
        unlinker = os.path.join(oat_path, "Unlinker.exe")
        game_ff = os.path.join(game_path, "zone", "english", f"{ff_name}.ff")
        zone_dump_dir = os.path.join(oat_path, "zone_dump")
        if os.path.isdir(zone_dump_dir):
            shutil.rmtree(zone_dump_dir, ignore_errors=True)

        main_search_path = os.path.join(game_path, "main")
        # Só os textos (localize) e as tabelas (stringtable: video/subtitles.csv): o .zone sai completo do mesmo
        # jeito (lista todos os assets) e o Unlinker não despeja imagens, modelos e sons. Testado com .ff reais do
        # MW2: dcemp 30 s -> 0,9 s, .zone e textos idênticos, e o .ff recompilado com --load tem os mesmos assets.
        cmd = [unlinker, game_ff, "--include-assets", "localize,stringtable"]
        # Com uma pasta "main" que não existe o Unlinker TRAVA (código 0xC0000409) e não gera nada: o Studio só
        # exige zone\english, então numa pasta do jogo sem "main" toda extração falhava sem explicação
        if os.path.isdir(main_search_path):
            cmd += ["--search-path", main_search_path]
        try:
            res = subprocess.run(
                cmd, cwd=oat_path, capture_output=True, text=True, errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                timeout=300
            )
        except subprocess.TimeoutExpired:
            return False, f"Tempo limite de 5 minutos excedido durante a extração de '{ff_name}.ff'.", 0

        if res.returncode != 0:
            # Extração incompleta (disco cheio, .FF danificado...): um .str cortado viraria falas faltando no jogo
            shutil.rmtree(zone_dump_dir, ignore_errors=True)
            lines = ((res.stdout or "") + "\n" + (res.stderr or "")).strip().splitlines()
            errors = [x for x in lines if "ERROR" in x] or lines[-3:]
            return False, f"O Unlinker não conseguiu extrair '{ff_name}.ff' por completo: " + " | ".join(errors[:3]), 0

        if not os.path.isdir(zone_dump_dir):
            return False, f"Unlinker não gerou zone_dump para '{ff_name}.ff'.", 0

        # O Unlinker grava em zone_dump\iw4 (jogo de 32 bits) ou zone_dump\iw4ms (jogo de 64 bits)
        candidates = [os.path.join(zone_dump_dir, "zone_raw", ff_name)]
        candidates += [os.path.join(zone_dump_dir, d, ff_name) for d in OAT_DUMP_GAME_DIRNAMES]
        candidates.append(os.path.join(zone_dump_dir, ff_name))
        extracted_ff_dir = next((c for c in candidates if os.path.isdir(c)), None)
        if not extracted_ff_dir:
            shutil.rmtree(zone_dump_dir, ignore_errors=True)
            return False, f"O arquivo '{ff_name}.ff' é um FastFile vazio (39B) e não possui textos.", 0

        loc_dir = os.path.join(extracted_ff_dir, "english", "localizedstrings")
        if not os.path.isdir(loc_dir):
            loc_dir = os.path.join(extracted_ff_dir, "localizedstrings")

        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
        os.makedirs(cache_ff_str_dir, exist_ok=True)
        str_count = 0
        extracted_str_names = []
        if os.path.isdir(loc_dir):
            for fname in sorted(os.listdir(loc_dir)):
                if fname.lower().endswith(".str"):
                    str_count += 1
                    extracted_str_names.append(fname)
                    dst_str = os.path.join(cache_ff_str_dir, fname)
                    if overwrite_str or not os.path.isfile(dst_str):
                        shutil.copy2(os.path.join(loc_dir, fname), dst_str)

        if ff_name.lower() == "common":
            extracted_csv = os.path.join(extracted_ff_dir, "video", "subtitles.csv")
            if os.path.isfile(extracted_csv):
                dst_orig_csv = os.path.join(self.extracted_video_dir, "subtitles.csv")
                shutil.copy2(extracted_csv, dst_orig_csv)

        target_zraw = os.path.join(oat_path, "zone_raw", ff_name)
        if os.path.isdir(target_zraw):
            shutil.rmtree(target_zraw, ignore_errors=True)
        os.makedirs(os.path.join(oat_path, "zone_raw"), exist_ok=True)
        shutil.move(extracted_ff_dir, target_zraw)

        dump_zsrc = os.path.join(zone_dump_dir, "zone_source", f"{ff_name}.zone")
        target_zone_file = os.path.join(target_zraw, "zone_source", f"{ff_name}.zone")
        if os.path.isfile(dump_zsrc):
            os.makedirs(os.path.join(target_zraw, "zone_source"), exist_ok=True)
            shutil.move(dump_zsrc, target_zone_file)

        if os.path.isfile(target_zone_file):
            with open(target_zone_file, "r", encoding="utf-8", errors="replace") as zf:
                cleaned_z = self._clean_zone_content(
                    zf.read(),
                    required_str_files=extracted_str_names,
                    is_common=(ff_name.lower() == "common")
                )
            with open(target_zone_file, "w", encoding="utf-8") as zf:
                zf.write(cleaned_z)
            cached_zone_path = os.path.join(self.extracted_zone_dir, f"{ff_name}.zone")
            with open(cached_zone_path, "w", encoding="utf-8") as czf:
                czf.write(cleaned_z)

        # --- LIMPEZA INTELIGENTE AUTOMÁTICA DA PASTA DO OAT ---
        keep_dirs = {"english", "zone_source", "video"} if ff_name.lower() == "common" else {"english", "zone_source"}
        if os.path.isdir(target_zraw):
            for item_name in os.listdir(target_zraw):
                if item_name.lower() not in keep_dirs:
                    item_p = os.path.join(target_zraw, item_name)
                    if os.path.isdir(item_p):
                        shutil.rmtree(item_p, ignore_errors=True)
                    else:
                        try:
                            os.remove(item_p)
                        except Exception:
                            pass

        shutil.rmtree(zone_dump_dir, ignore_errors=True)
        return True, "OK", str_count

    def extract_or_open_selected_ff(self):
        if self.is_busy:
            return
        sel = self.ff_tree.selection()
        if not sel:
            messagebox.showwarning("Aviso", "Selecione um arquivo .FF na lista da esquerda primeiro!")
            return

        ff_name = sel[0]
        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()

        problem = self._oat_setup_problem(game_path, oat_path)
        if problem:
            messagebox.showerror("Erro", problem)
            return

        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
        # Textos extraídos da outra versão do jogo (32 x 64 bits) não servem: descompacta de novo sem perguntar
        other_version = self._ff_cache_from_other_game_version(ff_name, game_path, oat_path)
        if other_version:
            logging.info(f"'{ff_name}.ff': textos extraídos de {other_version}, descompactando de novo.")
        if not other_version and os.path.isdir(cache_ff_str_dir) and any(f.endswith(".str") for f in os.listdir(cache_ff_str_dir)):
            resp = messagebox.askyesnocancel(
                "Textos já extraídos",
                f"Os arquivos de texto (.str) de '{ff_name}.ff' já foram extraídos.\n\n"
                f"• Clique em NÃO para abrir os textos imediatamente.\n"
                f"• Clique em SIM para descompactar o '{ff_name}.ff' novamente com o Unlinker."
            )
            if resp is None:
                return
            if not resp:
                self._load_strs_into_table(ff_name, cache_ff_str_dir)
                return

        game_ff = os.path.join(game_path, "zone", "english", f"{ff_name}.ff")
        if not os.path.isfile(game_ff):
            messagebox.showerror("Erro", f"Arquivo '{game_ff}' não encontrado.")
            return

        reason = self._translated_game_ff_reason(ff_name, game_path)
        if reason:
            messagebox.showerror(
                "O .FF do Jogo Está Traduzido",
                f"Não é seguro descompactar '{ff_name}.ff' agora: {reason}.\n\n"
                "Os textos extraídos seriam o PORTUGUÊS no lugar do inglês original, e isso estragaria a "
                "restauração do instalador e a tradução automática.\n\n"
                "Restaure o inglês original no jogo (pelo instalador ou pelo backup da Steam) e tente de novo."
            )
            return

        self.lbl_active_ff.config(text=f"Descompactando {ff_name}.ff e puxando textos...")

        def _restore_label():
            if self.current_ff_name:
                self.lbl_active_ff.config(text=f".FF Aberto: {self.current_ff_name}.ff")
            else:
                self.lbl_active_ff.config(text="Nenhum .FF aberto")

        def worker():
            self.is_busy = True
            try:
                ok, msg, _ = self._unlink_ff_to_zone_raw_and_cache(ff_name, game_path, oat_path, overwrite_str=True)
                if not ok:
                    self.root.after(0, _restore_label)
                    self.root.after(0, lambda m=msg: messagebox.showinfo("Aviso", m))
                    return
                self.root.after(0, self.refresh_ff_list)
                self.root.after(0, self._init_lqa_tab)
                self.root.after(0, self._load_strs_into_table, ff_name, cache_ff_str_dir)
            except Exception as e:
                # Antes a thread morria em silêncio e o aviso "Descompactando..." ficava na tela para sempre
                logging.error(f"Falha ao descompactar '{ff_name}.ff':\n" + traceback.format_exc())
                self.root.after(0, _restore_label)
                self.root.after(0, lambda err=str(e): messagebox.showerror(
                    "Erro ao Descompactar",
                    f"Não foi possível descompactar '{ff_name}.ff':\n\n{err}\n\n"
                    "Verifique se o jogo, o OAT ou outra janela não estão usando os arquivos e tente novamente."
                ))
            finally:
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    def extract_checked_ffs_batch(self):
        if self.is_busy:
            return

        target_ffs = sorted(self.checked_ffs)
        if not target_ffs:
            sel = self.ff_tree.selection()
            if sel:
                if messagebox.askyesno(
                    "Usar Arquivos Destacados?",
                    f"Nenhuma caixinha ☑ foi marcada, mas você destacou {len(sel)} arquivo(s) na lista.\n\n"
                    f"Deseja extrair os textos desses {len(sel)} arquivo(s) destacados?"
                ):
                    target_ffs = list(sel)
            if not target_ffs:
                messagebox.showwarning(
                    "Nenhum .FF Marcado",
                    "Marque as caixinhas ☑ nos arquivos .FF que deseja extrair (ou selecione com Shift e clique em '☑ Marcar Shift')."
                )
                return

        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()

        problem = self._oat_setup_problem(game_path, oat_path)
        if problem:
            messagebox.showerror("Erro", problem)
            return

        log_win = tk.Toplevel(self.root)
        log_win.title(f"Extraindo Textos em Lote ({len(target_ffs)} arquivos .FF)")
        log_win.geometry("880x540")
        log_win.transient(self.root)

        txt_log = tk.Text(log_win, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", wrap="word")
        txt_log.pack(fill="both", expand=True, padx=10, pady=(10, 5))

        pbar_var = tk.DoubleVar(value=0.0)
        pbar = ttk.Progressbar(log_win, variable=pbar_var, maximum=len(target_ffs))
        pbar.pack(fill="x", padx=10, pady=(0, 10))

        def safe_log(msg):
            try:
                self.root.after(0, self._append_log, txt_log, msg)
            except Exception:
                pass

        def worker():
            self.is_busy = True
            try:
                safe_log("=====================================================================")
                safe_log(f"INICIANDO EXTRAÇÃO EM LOTE DE {len(target_ffs)} ARQUIVO(S) .FF")
                safe_log("=====================================================================\n")

                extracted_with_str = 0
                empty_or_no_str = 0
                last_valid_ff = None

                for idx, ff_name in enumerate(target_ffs, start=1):
                    reason = self._translated_game_ff_reason(ff_name, game_path)
                    if reason:
                        empty_or_no_str += 1
                        safe_log(f"[{idx}/{len(target_ffs)}] ⛔ '{ff_name}.ff' NÃO extraído: {reason}. "
                                 "Restaure o inglês original no jogo antes de extrair.")
                        self.root.after(0, pbar_var.set, idx)
                        continue
                    safe_log(f"[{idx}/{len(target_ffs)}] Descompactando '{ff_name}.ff' com Unlinker.exe...")
                    ok, msg, str_cnt = self._unlink_ff_to_zone_raw_and_cache(
                        ff_name, game_path, oat_path, overwrite_str=True
                    )
                    if ok and str_cnt > 0:
                        extracted_with_str += 1
                        last_valid_ff = ff_name
                        safe_log(f"    ✅ Extraído e limpo: {str_cnt} arquivo(s) .str salvos.")
                    elif ok and str_cnt == 0:
                        empty_or_no_str += 1
                        safe_log(f"    ⚪ '{ff_name}.ff' descompactado, mas não contém arquivos .str de legenda.")
                    else:
                        empty_or_no_str += 1
                        safe_log(f"    ⚪ {msg}")

                    self.root.after(0, pbar_var.set, idx)
                    self.root.after(0, self.refresh_ff_list)

                safe_log("\n=====================================================================")
                safe_log("🎉 EXTRAÇÃO EM LOTE FINALIZADA (PASTA DO OAT LIMPA AUTOMATICAMENTE)!")
                safe_log(f"   • Arquivos .FF com textos (.str) extraídos: {extracted_with_str}")
                safe_log(f"   • Arquivos .FF sem legendas / vazios: {empty_or_no_str}")
                safe_log("=====================================================================")

                self.root.after(0, self._init_lqa_tab)
                if last_valid_ff:
                    cache_dir = os.path.join(self.extracted_str_dir, last_valid_ff)
                    self.root.after(0, self._load_strs_into_table, last_valid_ff, cache_dir)

            except Exception:
                safe_log("\n[ERRO NA EXTRAÇÃO EM LOTE]:\n" + traceback.format_exc())
            finally:
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    def _format_safe_str_value(self, raw_str):
        normalized = (
            self._normalize_dashes(raw_str)
            .replace("“", '"')
            .replace("”", '"')
            .replace("‘", "'")
            .replace("’", "'")
        )
        # Desfaz os escapes do .str (\" \n \\) num passo só, da esquerda para a direita: antes o "\\" ficava
        # como estava e o json.dumps o dobrava ("&&1 \\ &&2" virava "&&1 \\\\ &&2" no jogo)
        unescaped = re.sub(r'\\(["n\\])', lambda m: {"n": "\n"}.get(m.group(1), m.group(1)), normalized)
        return json.dumps(unescaped, ensure_ascii=False)[1:-1]

    @staticmethod
    def _with_source_edge_spaces(en_val, pt_val):
        """A tradução vai para o jogo com os mesmos espaços nas pontas do original ("Capture Limit:  " ->
        "Limite de captura:  "). O jogo junta esses textos a valores e a outros textos; sem o espaço, saía
        "Limite de captura:Ativado". O banco guarda a tradução sem os espaços (o editor os remove)."""
        core = pt_val.strip()
        if not core:
            return pt_val
        lead = en_val[:len(en_val) - len(en_val.lstrip(" \t"))]
        trail = en_val[len(en_val.rstrip(" \t")):]
        return lead + core + trail

    @staticmethod
    def _match_source_key_binds(en_val, pt_val):
        """O comando de tecla da tradução segue o do inglês DESTA versão do jogo. O banco tem um texto só por
        chave, mas o jogo de 32 bits usa [{+activate}] onde o de 64 bits usa [{+usereload}]: com o comando da
        outra versão, a dica mostrava a tecla errada. Só troca quando há um único comando diferente de cada lado."""
        bind_re = r"\[\{[^}]*\}\]"
        en_binds, pt_binds = re.findall(bind_re, en_val), re.findall(bind_re, pt_val)
        if len(en_binds) != len(pt_binds):
            return pt_val
        only_en, only_pt = set(en_binds) - set(pt_binds), set(pt_binds) - set(en_binds)
        if len(only_en) != 1 or len(only_pt) != 1:
            return pt_val
        return pt_val.replace(only_pt.pop(), only_en.pop())

    def _build_str_file_bytes(self, ff_name, order, entries, use_pt=True):
        out_lines = [
            f'// Dumped from fastfile "{ff_name}".\n',
            'VERSION             "1"\n',
            'CONFIG              "C:/trees/cod3/cod3/bin/StringEd.cfg"\n',
            'FILENOTES           ""\n\n'
        ]
        translated_count = 0
        for r_id in order:
            en_val = entries[r_id]["en"]
            if use_pt:
                pt_val = self.global_translations.get(r_id, "").strip()
                if pt_val:
                    translated_count += 1
                    chosen_txt = self._with_source_edge_spaces(en_val, self._match_source_key_binds(en_val, pt_val))
                else:
                    chosen_txt = en_val
            else:
                chosen_txt = en_val

            safe_txt = self._format_safe_str_value(chosen_txt)
            out_lines.append(f'REFERENCE           {r_id}\n')
            out_lines.append(f'LANG_ENGLISH        "{safe_txt}"\n\n')
        out_lines.append("ENDMARKER\n")
        return "".join(out_lines).encode("windows-1252", errors="replace"), translated_count

    # =========================================================================
    # PASSO 3: COMPILAÇÃO 1:1 NOS .FF DE ORIGEM (.STR GERAL | .STR+.CSV NO COMMON.FF)
    # =========================================================================
    def _prepare_ff_for_link(self, ff_name, game_path, oat_path, safe_log):
        """Gera os .str traduzidos (e o CSV no common) em OAT/zone_raw/<ff>. Deve rodar em sequência,
        pois o Unlinker usa pastas compartilhadas do OAT. Devolve o 'job' para o Linker ou None."""
        is_common = (ff_name.lower() == "common")
        linker = os.path.join(oat_path, "Linker.exe")
        orig_ff_path = os.path.join(game_path, "zone", "english", f"{ff_name}.ff")
        if not os.path.isfile(orig_ff_path):
            safe_log(f" [!] Arquivo original não encontrado: {orig_ff_path}")
            return False

        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
        zraw_ff_dir = os.path.join(oat_path, "zone_raw", ff_name)
        zone_file = os.path.join(zraw_ff_dir, "zone_source", f"{ff_name}.zone")

        # .zone/.str extraídos da outra versão do jogo (32 x 64 bits): as chaves podem ter mudado, então o .FF é
        # descompactado de novo e os .str em inglês são substituídos (senão as falas novas ficavam de fora)
        other_version = self._ff_cache_from_other_game_version(ff_name, game_path, oat_path)
        if other_version:
            safe_log(f" -> Os textos extraídos de '{ff_name}.ff' são de outra versão do jogo ({other_version}). "
                     "Descompactando de novo...")

        if other_version or not os.path.isfile(zone_file) or not os.path.isdir(cache_ff_str_dir):
            needs_new_str = other_version or not os.path.isdir(cache_ff_str_dir)
            reason = self._translated_game_ff_reason(ff_name, game_path) if needs_new_str else None
            if reason:
                safe_log(f" [!] Ignorando '{ff_name}.ff': os textos precisam ser extraídos de novo e {reason}.")
                return False
            safe_log(f" -> Descompactando '{ff_name}.ff' com Unlinker.exe...")
            ok, msg, _ = self._unlink_ff_to_zone_raw_and_cache(ff_name, game_path, oat_path,
                                                               overwrite_str=bool(other_version))
            if not ok:
                safe_log(f" [!] Ignorando '{ff_name}.ff': {msg}")
                return False

        if not os.path.isdir(cache_ff_str_dir):
            return False

        str_files = [f for f in sorted(os.listdir(cache_ff_str_dir)) if f.lower().endswith(".str")]
        if not str_files and not is_common:
            safe_log(f" -> '{ff_name}.ff' não possui arquivos .str. Pulando.")
            return False

        ui_dir = os.path.join(zraw_ff_dir, "ui")
        if os.path.isdir(ui_dir):
            shutil.rmtree(ui_dir, ignore_errors=True)

        if not is_common:
            accidental_vid_dir = os.path.join(zraw_ff_dir, "video")
            if os.path.isdir(accidental_vid_dir):
                shutil.rmtree(accidental_vid_dir, ignore_errors=True)

        if os.path.isfile(zone_file):
            with open(zone_file, "r", encoding="utf-8", errors="replace") as zf:
                cleaned_z = self._clean_zone_content(zf.read(), required_str_files=str_files, is_common=is_common)
            with open(zone_file, "w", encoding="utf-8") as zf:
                zf.write(cleaned_z)
            with open(os.path.join(self.extracted_zone_dir, f"{ff_name}.zone"), "w", encoding="utf-8") as czf:
                czf.write(cleaned_z)

        target_loc_dir = os.path.join(zraw_ff_dir, "english", "localizedstrings")
        if os.path.isdir(target_loc_dir):
            shutil.rmtree(target_loc_dir, ignore_errors=True)
        os.makedirs(target_loc_dir, exist_ok=True)

        translated_count_in_ff = 0
        total_count_in_ff = 0

        if is_common:
            if not self.csv_rows_data:
                # Sem a tabela carregada o common.ff sairia com um subtitles.csv VAZIO: todos os vídeos do jogo
                # ficariam sem legenda (inclusive em inglês)
                safe_log(" [!] Ignorando 'common.ff': o 'video/subtitles.csv' não está carregado. Abra a Aba 2 e use "
                         "'Extrair' ou 'Importar subtitles.csv' antes de compilar.")
                return False
            csv_bytes = self._build_subtitles_csv_bytes(use_pt=True)
            target_vid_dir = os.path.join(zraw_ff_dir, "video")
            os.makedirs(target_vid_dir, exist_ok=True)
            with open(os.path.join(target_vid_dir, "subtitles.csv"), "wb") as fc:
                fc.write(csv_bytes)
            with open(os.path.join(self.translated_video_dir, "subtitles.csv"), "wb") as f_out:
                f_out.write(csv_bytes)
            safe_log(f"    🎬 [EXCLUSIVO common.ff] StringTable 'video/subtitles.csv' ({len(self.csv_rows_data)} linhas) injetada!")

        for sfname in str_files:
            src_str_path = os.path.join(cache_ff_str_dir, sfname)
            order, entries = self._parse_str_file_entries(src_str_path)
            total_count_in_ff += len(order)

            str_bytes, t_cnt = self._build_str_file_bytes(ff_name, order, entries, use_pt=True)
            translated_count_in_ff += t_cnt

            dst_str_path = os.path.join(target_loc_dir, sfname)
            with open(dst_str_path, "wb") as f:
                f.write(str_bytes)

        if translated_count_in_ff == 0 and not is_common and ff_name.lower() != "patch":
            safe_log(f" -> '{ff_name}.ff' tem 0 linhas traduzidas no JSON. Pulando.")
            return None

        # Higienização prévia preventiva para clonagem binária 1:1 rápida via Linker.exe (--load)
        keep_dirs = {"english", "zone_source", "video"} if is_common else {"english", "zone_source"}
        if os.path.isdir(zraw_ff_dir):
            for item_name in os.listdir(zraw_ff_dir):
                if item_name.lower() not in keep_dirs:
                    item_p = os.path.join(zraw_ff_dir, item_name)
                    if os.path.isdir(item_p):
                        shutil.rmtree(item_p, ignore_errors=True)
                    else:
                        try:
                            os.remove(item_p)
                        except Exception:
                            pass

        return {
            "ff_name": ff_name,
            "orig_ff_path": orig_ff_path,
            "zraw_ff_dir": zraw_ff_dir,
            "linker": linker,
            "oat_path": oat_path,
            "mode_desc": ".STR + video/subtitles.csv" if is_common else "Somente .STR",
            "translated": translated_count_in_ff,
            "total": total_count_in_ff,
        }

    def _link_prepared_ff(self, job, safe_log):
        """Executa o Linker.exe numa pasta temporária PRÓPRIA do .FF (permite compilar vários em paralelo)."""
        ff_name = job["ff_name"]
        work_dir = tempfile.mkdtemp(prefix=f"MW2_link_{ff_name}_")
        try:
            shutil.copytree(job["zraw_ff_dir"], os.path.join(work_dir, "zone_raw", ff_name))
            out_dir = os.path.join(work_dir, "zone_out")
            os.makedirs(out_dir, exist_ok=True)
            built_ff = os.path.join(out_dir, f"{ff_name}.ff")
            cmd = [
                job["linker"], "-v",
                "--load", job["orig_ff_path"],
                "--base-folder", work_dir,
                "--output-folder", out_dir,
                ff_name,
            ]
            safe_log(f" -> [{ff_name}] Compilando [{job['mode_desc']}] ({job['translated']}/{job['total']} linhas .str)...")
            try:
                res = subprocess.run(
                    cmd, cwd=job["oat_path"], capture_output=True, text=True, errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    timeout=300
                )
            except subprocess.TimeoutExpired:
                safe_log(f"    ❌ [{ff_name}] TIMEOUT: o Linker.exe excedeu 5 minutos.")
                return False

            if os.path.isfile(built_ff) and res.returncode == 0:
                # O OAT 1.1 avisa quando o .FF compilado ficou sem algo que o original tem
                lost = [x for x in ((res.stdout or "") + "\n" + (res.stderr or "")).splitlines()
                        if "but the built zone does not" in x or "are missing from the built zone" in x]
                if lost:
                    safe_log(f"    ⚠ [{ff_name}] O .FF compilado ficou sem itens do original "
                             "(extraia os textos de novo):\n" + "\n".join(lost[:5]))
                dest_ff = os.path.join(self.recompiled_dir, f"{ff_name}.ff")
                tmp_dest = dest_ff + ".tmp"
                shutil.copy2(built_ff, tmp_dest)
                os.replace(tmp_dest, dest_ff)
                safe_log(f"    ✅ [{ff_name}] gerado com sucesso ({os.path.getsize(dest_ff)/1024.0:,.1f} KB)!")
                return True
            err_txt = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
            safe_log(f"    ❌ [{ff_name}] Falha ao compilar:\n{err_txt}")
            return False
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    def _compile_single_ff_worker(self, ff_name, game_path, oat_path, safe_log):
        """Prepara e compila um único .FF (sequencial)."""
        job = self._prepare_ff_for_link(ff_name, game_path, oat_path, safe_log)
        return bool(job) and self._link_prepared_ff(job, safe_log)

    def compile_selected_ff_only(self):
        if self.is_busy:
            return
        sel = self.ff_tree.selection()
        if not sel:
            if self.current_ff_name:
                sel = [self.current_ff_name]
            else:
                messagebox.showwarning("Aviso", "Selecione um arquivo .FF na lista da esquerda primeiro!")
                return

        self._run_compilation_dialog(list(sel), title=f"Compilando {len(sel)} arquivo(s) .FF")

    def _get_extracted_ff_list(self):
        game_path = self.game_dir.get().strip()
        zone_dir = os.path.join(game_path, "zone", "english")
        extracted_ffs = []
        if os.path.isdir(self.extracted_str_dir):
            for dname in sorted(os.listdir(self.extracted_str_dir)):
                dpath = os.path.join(self.extracted_str_dir, dname)
                if not is_singleplayer_ff(dname):
                    continue  # o multiplayer não é traduzido (nem compilado, nem vai para o pacote)
                if os.path.isdir(dpath) and any(f.lower().endswith(".str") for f in os.listdir(dpath)):
                    if not os.path.isdir(zone_dir) or os.path.isfile(os.path.join(zone_dir, f"{dname}.ff")):
                        extracted_ffs.append(dname)
        return extracted_ffs

    def compile_all_translated_ffs(self):
        if self.is_busy:
            return
        self._commit_current_row()
        self._commit_current_csv_row()
        self._save_config_and_memory()

        if not self.global_translations:
            messagebox.showwarning("Aviso", "O banco JSON ainda não possui traduções salvas!")
            return

        extracted_ffs = self._get_extracted_ff_list()
        if not extracted_ffs:
            messagebox.showwarning("Aviso", "Nenhum arquivo .FF foi extraído ainda na pasta 'translation/exported/str'.")
            return

        crit_issues = self._get_critical_sanity_issues()
        if crit_issues:
            msg_warn = (
                f"Foram detectadas {len(crit_issues)} inconsistência(s) crítica(s) de sintaxe (como tags %s ausentes ou [{{ não fechadas) que podem crashar o jogo!\n\n"
                f"Deseja abrir o Sanity Check para revisar e corrigir antes de compilar?\n\n"
                f"(Clique em 'Sim' para abrir o Sanity Check ou 'Não' para continuar a compilação mesmo assim)"
            )
            ans = messagebox.askyesno("🚨 Alerta de Integridade Pré-Compilação", msg_warn)
            if ans:
                self.open_sanity_check_dialog()
                return

        self._run_compilation_dialog(
            extracted_ffs,
            title="Compilando Todos os .FF Traduzidos (common.ff = .STR+.CSV | Demais = Somente .STR)"
        )

    def _run_compilation_dialog(self, ff_names_list, title="Compilando .FF"):
        oat_problem = oat_cannot_open_game(self.oat_dir.get().strip(), self.game_dir.get().strip())
        if oat_problem:
            messagebox.showerror(
                "OAT de 32 bits",
                f"O OAT não consegue abrir os .FF deste jogo: {oat_problem}.\n\n"
                f"Copie o OAT de 64 bits para a pasta OAT deste Studio:\n{self.local_oat_dir}")
            return
        self._commit_current_row()
        self._commit_current_csv_row()
        # Carrega o CSV aqui (thread principal): a thread de compilação não deve mexer em widgets do Tk
        self._ensure_csv_loaded_silently()
        self.save_csv_translations(show_msg=False)

        # Validação Anti-Crash de parâmetros de formatação
        crash_prone = self._check_compilation_tag_errors(ff_names_list)
        if crash_prone:
            sample_keys = [f"• {k} ({', '.join(missing)})" for k, missing in crash_prone[:5]]
            sample_str = "\n".join(sample_keys)
            more = f"\n... e mais {len(crash_prone) - 5} linha(s)" if len(crash_prone) > 5 else ""
            msg = (
                f"Atenção! Foram detectadas {len(crash_prone)} string(s) com códigos de formatação "
                f"(%s, %d, &&) ausentes ou sobrando na tradução:\n\n{sample_str}{more}\n\n"
                f"No Call of Duty, parâmetros faltando ou sobrando podem causar erro fatal (crash) do jogo.\n\n"
                f"Deseja continuar com a compilação mesmo assim?"
            )
            if not messagebox.askyesno("Validação Anti-Crash de FastFiles", msg):
                return

        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()
        zone_dir = os.path.join(game_path, "zone", "english")

        log_win = tk.Toplevel(self.root)
        log_win.title(title)
        log_win.geometry("920x580")
        log_win.transient(self.root)

        txt_log = tk.Text(log_win, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", wrap="word")
        txt_log.pack(fill="both", expand=True, padx=10, pady=10)

        btn_bar = ttk.Frame(log_win, padding=(10, 0, 10, 10))
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="📂 Abrir Pasta 'FF_Recompilados'", command=self.open_recompiled_folder).pack(side="left", padx=5)
        ttk.Button(
            btn_bar, text="📂 Abrir Pasta do Jogo (zone\\english)",
            command=lambda: os.startfile(zone_dir) if os.name == "nt" else None
        ).pack(side="left", padx=5)

        def safe_log(msg):
            try:
                self.root.after(0, self._append_log, txt_log, msg)
            except Exception:
                pass

        def worker():
            self.is_busy = True
            try:
                safe_log("=====================================================================")
                safe_log(f"INICIANDO COMPILAÇÃO ({len(ff_names_list)} arquivo(s))")
                safe_log(" • Regra: common.ff compila .STR + video/subtitles.csv (StringTable)")
                safe_log(" • Regra: Todos os demais .ff compilam SOMENTE .STR")
                safe_log("=====================================================================\n")

                t0 = time.time()
                # Fase 1 (sequencial): Unlinker + geração dos .str/.csv nas pastas do OAT
                jobs = []
                for ff_name in ff_names_list:
                    job = self._prepare_ff_for_link(ff_name, game_path, oat_path, safe_log)
                    if job:
                        jobs.append(job)

                # Fase 2 (paralela): cada Linker.exe roda numa pasta temporária própria
                workers = max(1, min(6, int((os.cpu_count() or 2) * 0.75), len(jobs) or 1))
                if len(jobs) > 1:
                    safe_log(f"\n🚀 Compilando {len(jobs)} .FF em paralelo ({workers} ao mesmo tempo)...\n")
                compiled_ok = []
                with ThreadPoolExecutor(max_workers=workers) as ex:
                    futures = {ex.submit(self._link_prepared_ff, job, safe_log): job["ff_name"] for job in jobs}
                    for fut in futures:
                        ff_name = futures[fut]
                        try:
                            if fut.result():
                                compiled_ok.append(f"{ff_name}.ff")
                        except Exception:
                            safe_log(f"    ❌ [{ff_name}] Erro inesperado:\n{traceback.format_exc()}")
                compiled_ok.sort()
                safe_log(f"\n⏱️ Tempo total: {time.time() - t0:,.1f} s")

                safe_log("\n=====================================================================")
                safe_log(f"🎉 PROCESSO CONCLUÍDO! {len(compiled_ok)} arquivo(s) compilado(s) em 'FF_Recompilados':")
                if compiled_ok:
                    safe_log(f"   {', '.join(compiled_ok)}")
                    safe_log("\n👉 Copie os arquivos da pasta 'FF_Recompilados' para 'zone\\english' do jogo!")
                safe_log("=====================================================================")

                self.root.after(0, self.refresh_ff_list)
            except Exception:
                safe_log("\n[ERRO]:\n" + traceback.format_exc())
            finally:
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    # =========================================================================
    # PASSO 4: EXPORTADOR DE PACOTE PARA O INSTALADOR (.DAT)
    # =========================================================================
    def _unified_package_games(self):
        """Pastas das duas versões do jogo para o instalador único: ({"32bit": pasta, "64bit": pasta}, "").
        Sem a pasta da outra versão preenchida: (None, "") e o pacote sai só para a versão da pasta principal.
        Se a pasta preenchida não serve: (None, motivo)."""
        other = self.game_dir_other.get().strip()
        if not other:
            return None, ""
        main = self.game_dir.get().strip()
        games = {}
        for path in (main, other):
            arch = game_dir_arch(path)
            if not arch or not os.path.isdir(os.path.join(path, "zone", "english")):
                return None, f"Não encontrei o {GAME_SP_EXE} e a pasta zone\\english do MW2 em:\n{path or '(vazio)'}"
            if arch in games:
                return None, (f"As duas pastas são do MW2 de {GAME_ARCH_LABELS[arch]}:\n{main}\n{other}\n\n"
                              "O instalador único precisa de uma pasta de cada versão (32 e 64 bits).")
            games[arch] = path
        for path in games.values():
            problem = self._oat_setup_problem(path, self.oat_dir.get().strip())
            if problem:
                return None, problem
        return games, ""

    def _extract_originals_for_package(self, game_path, oat_path, dest_dir, safe_log):
        """Extrai os textos e o .zone de todos os .FF da campanha direto do jogo original, cada um na sua pasta
        (dest_dir\\<ff>), em paralelo. Não usa nem altera 'translation/exported', que guarda uma versão só."""
        zone_dir = os.path.join(game_path, "zone", "english")
        names = sorted(os.path.splitext(f)[0] for f in os.listdir(zone_dir)
                       if f.lower().endswith(".ff") and is_singleplayer_ff(f))
        if not names:
            raise RuntimeError(f"Nenhum .FF da campanha em '{zone_dir}'.")
        for ff_name in names:
            reason = self._translated_game_ff_reason(ff_name, game_path)
            if reason:
                raise RuntimeError(f"O pacote precisa dos .FF originais em inglês, mas {reason}.\nPasta: {game_path}\n"
                                   "Restaure o inglês nesse jogo e gere o pacote de novo.")

        def unlink(ff_name):
            out = os.path.join(dest_dir, ff_name)
            os.makedirs(out, exist_ok=True)
            res = subprocess.run(
                [os.path.join(oat_path, "Unlinker.exe"), os.path.join(zone_dir, f"{ff_name}.ff"),
                 "--include-assets", "localize,stringtable", "-o", out],
                cwd=out, capture_output=True, text=True, errors="replace", timeout=300,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if res.returncode != 0:
                tail = ((res.stdout or "") + "\n" + (res.stderr or "")).strip().splitlines()[-3:]
                raise RuntimeError(f"O Unlinker não conseguiu extrair '{ff_name}.ff' de '{game_path}': " + " | ".join(tail))

        workers = max(1, min(6, int((os.cpu_count() or 2) * 0.75)))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(unlink, names))
        safe_log(f"    {len(names)} .FF da campanha lidos.")
        return names

    def _write_version_to_package(self, payload_zip, arch, game_path, src_dir, ff_names, safe_log):
        """Grava os textos de uma versão do jogo no pacote, em '<versão>/<ff>/...'. Devolve a lista de .FF dela."""
        fastfiles = []
        for ff_name in ff_names:
            is_common = ff_name.lower() == "common"
            ff_dir = os.path.join(src_dir, ff_name)
            loc_dir = os.path.join(ff_dir, "english", "localizedstrings")
            str_files = (sorted(f for f in os.listdir(loc_dir) if f.lower().endswith(".str"))
                         if os.path.isdir(loc_dir) else [])
            if not str_files:
                continue
            base = f"{arch}/{ff_name}"
            translated = total = 0
            members = []
            for sfname in str_files:
                order, entries = self._parse_str_file_entries(os.path.join(loc_dir, sfname))
                pt_bytes, count = self._build_str_file_bytes(ff_name, order, entries, use_pt=True)
                en_bytes, _ = self._build_str_file_bytes(ff_name, order, entries, use_pt=False)
                translated += count
                total += len(order)
                members += [(f"{base}/str_pt/{sfname}", pt_bytes), (f"{base}/str_en/{sfname}", en_bytes)]
            if translated == 0 and not is_common:
                safe_log(f" [Pulando] '{ff_name}.ff' (0 strings traduzidas).")
                continue

            if is_common:
                csv_path = os.path.join(ff_dir, "video", "subtitles.csv")
                rows = (self._subtitle_rows_from_files(csv_path, os.path.join(loc_dir, "common.str"))
                        if os.path.isfile(csv_path) else [])
                if not rows:
                    raise RuntimeError(f"O 'video/subtitles.csv' não foi encontrado no common.ff de '{game_path}'.")
                members += [(f"{base}/video_pt/subtitles.csv", self._build_subtitles_csv_bytes(True, rows)),
                            (f"{base}/video_en/subtitles.csv", self._build_subtitles_csv_bytes(False, rows))]

            with open(os.path.join(ff_dir, "zone_source", f"{ff_name}.zone"), "r", encoding="utf-8",
                      errors="replace") as f:
                zone_text = self._clean_zone_content(f.read(), required_str_files=str_files, is_common=is_common)
            members.append((f"{base}/zone_source/{ff_name}.zone", zone_text.encode("utf-8")))
            for name, data in members:
                payload_zip.writestr(name, data)

            orig_ff = os.path.join(game_path, "zone", "english", f"{ff_name}.ff")
            fastfiles.append({
                "ff_name": ff_name, "str_files": str_files, "has_video_csv": is_common,
                "translated_strings": translated, "total_strings": total,
                "orig_size": os.path.getsize(orig_ff), "orig_sha1": self._sha1_of_file(orig_ff),
            })
            safe_log(f" ✅ [{GAME_ARCH_LABELS[arch]}] '{ff_name}.ff': {translated}/{total} linhas"
                     + (f" + legendas dos vídeos ({len(rows)})" if is_common else ""))
        return fastfiles

    def export_installer_payload(self):
        if self.is_busy:
            return
        unified_games, problem = self._unified_package_games()
        if problem:
            messagebox.showerror("Instalador Único (32 + 64 bits)", problem)
            return
        self._commit_current_row()
        self._commit_current_csv_row()
        # Carrega o CSV aqui (thread principal): a thread de exportação não deve mexer em widgets do Tk
        self._ensure_csv_loaded_silently()
        self.save_csv_translations(show_msg=False)

        if not self.global_translations:
            messagebox.showwarning("Aviso", "Ainda não há traduções salvas no banco JSON para exportar!")
            return

        extracted_ffs = [] if unified_games else self._get_extracted_ff_list()
        if not extracted_ffs and not unified_games:
            messagebox.showwarning("Aviso", "Extraia os arquivos .FF da campanha primeiro antes de gerar o pacote.")
            return

        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()

        log_win = tk.Toplevel(self.root)
        log_win.title(f"Exportando Pacote para o Instalador ({PAYLOAD_FILENAME})")
        log_win.geometry("920x580")
        log_win.transient(self.root)

        txt_log = tk.Text(log_win, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", wrap="word")
        txt_log.pack(fill="both", expand=True, padx=10, pady=10)

        btn_bar = ttk.Frame(log_win, padding=(10, 0, 10, 10))
        btn_bar.pack(fill="x")
        ttk.Button(
            btn_bar, text="📂 Abrir Pasta 'Pacote_Instalador'", command=self.open_installer_pkg_folder
        ).pack(side="left", padx=5)
        ttk.Button(
            btn_bar, text="🔨 Ir para Aba 3 (Gerar .EXE)", command=lambda: (log_win.destroy(), self.notebook.select(self.tab_exe))
        ).pack(side="right", padx=5)

        def safe_log(msg):
            try:
                self.root.after(0, self._append_log, txt_log, msg)
            except Exception:
                pass

        def worker():
            self.is_busy = True
            payload_path = os.path.join(self.installer_pkg_dir, PAYLOAD_FILENAME)
            # Gravado com outro nome e trocado só no fim: um erro no meio não deixa um pacote incompleto no lugar
            payload_tmp = payload_path + ".tmp"
            extract_tmp = None
            try:
                os.makedirs(self.installer_pkg_dir, exist_ok=True)

                safe_log("=====================================================================")
                safe_log("GERANDO PACOTE DE DISTRIBUIÇÃO PARA O INSTALADOR (PT-BR + BACKUP EN)")
                safe_log("=====================================================================\n")

                manifest = {
                    "project": "Call of Duty: Modern Warfare 2 (2009) - Tradução PT-BR",
                    "author": self.inst_author_var.get().strip() or "Caikera",
                    "discord": self.inst_discord_lbl_var.get().strip() or "Discord - caikera_",
                    "format_version": "11.0",
                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "total_global_translated": len(self.global_translations),
                    "fastfiles": []
                }
                # Versão do jogo usada para gerar o pacote (32 ou 64 bits): o instalador só instala na mesma versão,
                # porque o .zone declara o jogo (IW4/IW4MS) e os .FF das duas versões são diferentes
                game_arch = game_dir_arch(game_path)
                if unified_games:
                    manifest["format_version"] = "12.0"
                    manifest["versions"] = {}
                    safe_log("• Instalador ÚNICO: o pacote leva as versões de 32 e de 64 bits do jogo.\n")
                elif game_arch:
                    manifest["game_arch"] = game_arch
                    safe_log(f"• Versão do jogo do pacote: {GAME_ARCH_LABELS[game_arch]} ({GAME_SP_EXE}).\n")
                else:
                    safe_log(f"⚠️ Não foi possível ler o {GAME_SP_EXE} da pasta do jogo: o pacote será tratado como "
                             "da versão de 32 bits.\n")

                compression_mode = getattr(zipfile, "ZIP_LZMA", zipfile.ZIP_DEFLATED)

                game_zone_dir = os.path.join(game_path, "zone", "english")
                record_signatures = os.path.isdir(game_zone_dir) and not unified_games
                if record_signatures and os.path.isfile(os.path.join(game_zone_dir, "mw2_traducao_status.json")):
                    # O jogo do desenvolvedor já está com a tradução instalada: os .FF não são os originais
                    record_signatures = False
                    safe_log("⚠️ A tradução está instalada no seu jogo: a verificação de versão dos .FF NÃO será "
                             "gravada no pacote (restaure o Inglês antes de exportar para habilitá-la).\n")
                elif record_signatures:
                    safe_log("• Registrando tamanho/hash dos .FF originais para o instalador verificar a versão do jogo...\n")

                with zipfile.ZipFile(payload_tmp, "w", compression=compression_mode) as payload_zip:
                    if unified_games:
                        extract_tmp = tempfile.mkdtemp(prefix="MW2_pacote_unico_")
                    for arch, arch_game in sorted((unified_games or {}).items()):
                        safe_log(f"\n--- MW2 de {GAME_ARCH_LABELS[arch]}: {arch_game}")
                        src_dir = os.path.join(extract_tmp, arch)
                        names = self._extract_originals_for_package(arch_game, oat_path, src_dir, safe_log)
                        manifest["versions"][arch] = {"fastfiles": self._write_version_to_package(
                            payload_zip, arch, arch_game, src_dir, names, safe_log)}

                    for ff_name in extracted_ffs:
                        is_common = (ff_name.lower() == "common")
                        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
                        if not os.path.isdir(cache_ff_str_dir):
                            continue

                        # Textos extraídos da outra versão do jogo (32 x 64 bits): extrai de novo, senão o pacote
                        # levaria as chaves e o .zone da versão errada
                        other_version = self._ff_cache_from_other_game_version(ff_name, game_path, oat_path)
                        if other_version:
                            skip_reason = (self._oat_setup_problem(game_path, oat_path) and "o OAT não está pronto "
                                           "para extrair de novo") or self._translated_game_ff_reason(ff_name, game_path)
                            if skip_reason:
                                safe_log(f" [!] Ignorando '{ff_name}.ff': os textos extraídos são de outra versão do "
                                         f"jogo ({other_version}) e {skip_reason}.")
                                continue
                            safe_log(f" -> Os textos extraídos de '{ff_name}.ff' são de outra versão do jogo "
                                     f"({other_version}). Descompactando de novo...")
                            ok, msg, _ = self._unlink_ff_to_zone_raw_and_cache(ff_name, game_path, oat_path,
                                                                               overwrite_str=True)
                            if not ok:
                                safe_log(f" [!] Ignorando '{ff_name}.ff': {msg}")
                                continue

                        str_files = [f for f in sorted(os.listdir(cache_ff_str_dir)) if f.lower().endswith(".str")]
                        if not str_files:
                            continue

                        cached_zone_file = os.path.join(self.extracted_zone_dir, f"{ff_name}.zone")
                        oat_zone_file = os.path.join(oat_path, "zone_raw", ff_name, "zone_source", f"{ff_name}.zone")

                        zone_content = None
                        if os.path.isfile(cached_zone_file):
                            with open(cached_zone_file, "r", encoding="utf-8", errors="replace") as zone_fp:
                                zone_content = self._clean_zone_content(zone_fp.read(), required_str_files=str_files, is_common=is_common)
                            with open(cached_zone_file, "w", encoding="utf-8") as czf:
                                czf.write(zone_content)
                        elif os.path.isfile(oat_zone_file):
                            with open(oat_zone_file, "r", encoding="utf-8", errors="replace") as zone_fp:
                                zone_content = self._clean_zone_content(zone_fp.read(), required_str_files=str_files, is_common=is_common)
                            with open(cached_zone_file, "w", encoding="utf-8") as czf:
                                czf.write(zone_content)
                        elif os.path.isdir(game_path) and os.path.isfile(os.path.join(oat_path, "Unlinker.exe")):
                            safe_log(f" -> Extraindo '{ff_name}.zone' ausente com Unlinker.exe...")
                            ok, _, _ = self._unlink_ff_to_zone_raw_and_cache(ff_name, game_path, oat_path)
                            if ok and os.path.isfile(cached_zone_file):
                                with open(cached_zone_file, "r", encoding="utf-8", errors="replace") as zone_fp:
                                    zone_content = self._clean_zone_content(zone_fp.read(), required_str_files=str_files, is_common=is_common)

                        if not zone_content:
                            zone_tag = expected_zone_game_tag(game_path) or OAT_ZONE_GAME_TAGS["32bit"]
                            z_lines = ["// Call Of Duty: Modern Warfare 2\n", f">game,{zone_tag}\n\n"]
                            for sf in str_files:
                                s_base = os.path.splitext(sf)[0]
                                z_lines.append(f"localize,{s_base}\n")
                            if is_common:
                                z_lines.append("stringtable,video/subtitles.csv\n")
                            zone_content = "".join(z_lines)

                        if is_common and not self.csv_rows_data:
                            safe_log(" ⛔ 'common.ff' NÃO incluído: o 'video/subtitles.csv' não está carregado "
                                     "(o instalador gravaria uma tabela de legendas vazia). Carregue-o na Aba 2.")
                            continue
                        if is_common:
                            csv_pt_bytes = self._build_subtitles_csv_bytes(use_pt=True)
                            csv_en_bytes = self._build_subtitles_csv_bytes(use_pt=False)
                            payload_zip.writestr(f"{ff_name}/video_pt/subtitles.csv", csv_pt_bytes)
                            payload_zip.writestr(f"{ff_name}/video_en/subtitles.csv", csv_en_bytes)
                            safe_log(f"    🎬 Embutido 'video/subtitles.csv' ({len(self.csv_rows_data)} linhas) exclusivamente em common.ff!")

                        ff_translated_count = 0
                        ff_total_count = 0
                        str_payloads = []

                        for sfname in str_files:
                            src_str_path = os.path.join(cache_ff_str_dir, sfname)
                            order, entries = self._parse_str_file_entries(src_str_path)
                            ff_total_count += len(order)

                            pt_bytes, t_cnt = self._build_str_file_bytes(ff_name, order, entries, use_pt=True)
                            en_bytes, _ = self._build_str_file_bytes(ff_name, order, entries, use_pt=False)
                            ff_translated_count += t_cnt
                            str_payloads.append((sfname, pt_bytes, en_bytes))

                        if ff_translated_count == 0 and not is_common:
                            safe_log(f" [Pulando] '{ff_name}.ff' (0 strings traduzidas).")
                            continue

                        payload_zip.writestr(f"{ff_name}/zone_source/{ff_name}.zone", zone_content.encode("utf-8"))

                        for sfname, pt_bytes, en_bytes in str_payloads:
                            payload_zip.writestr(f"{ff_name}/str_pt/{sfname}", pt_bytes)
                            payload_zip.writestr(f"{ff_name}/str_en/{sfname}", en_bytes)

                        ff_entry = {
                            "ff_name": ff_name,
                            "str_files": str_files,
                            "has_video_csv": is_common,
                            "translated_strings": ff_translated_count,
                            "total_strings": ff_total_count
                        }
                        # Assinatura do .FF original (o instalador avisa se o jogo do usuário for de outra versão)
                        if record_signatures:
                            orig_ff = os.path.join(game_zone_dir, f"{ff_name}.ff")
                            if os.path.isfile(orig_ff):
                                ff_entry["orig_size"] = os.path.getsize(orig_ff)
                                ff_entry["orig_sha1"] = self._sha1_of_file(orig_ff)
                        manifest["fastfiles"].append(ff_entry)

                        extra_tag = " + [video/subtitles.csv]" if is_common else ""
                        safe_log(
                            f" ✅ Embutido '{ff_name}.ff': {len(str_files)} arquivo(s) .str "
                            f"({ff_translated_count}/{ff_total_count} aplicadas){extra_tag}"
                        )

                    # Arquivos extras (ex.: main/video/legal.bik): instalados no jogo no mesmo caminho relativo
                    manifest["extra_files"] = []
                    for full_path, rel_path in collect_installer_extras(self.base_dir):
                        compress = (zipfile.ZIP_STORED if rel_path.lower().endswith(STORED_EXTENSIONS)
                                    else compression_mode)
                        payload_zip.write(full_path, EXTRAS_ARCHIVE_PREFIX + rel_path, compress_type=compress)
                        size = os.path.getsize(full_path)
                        manifest["extra_files"].append({
                            "path": rel_path, "size": size, "sha1": self._sha1_of_file(full_path)
                        })
                        safe_log(f" 🎬 Arquivo extra embutido: {rel_path.replace('/', chr(92))} ({size / 1024.0:,.1f} KB)")
                    if not manifest["extra_files"]:
                        extras_root = os.path.join(self.base_dir, EXTRAS_DIRNAME)
                        safe_log(f" ⚠️ Nenhum arquivo extra (vídeos) no pacote: a pasta '{extras_root}' está vazia.\n"
                                 f"    Para incluir o legal.bik, coloque-o em '{os.path.join(extras_root, 'main', 'video')}'"
                                 " e atualize o pacote de novo.")

                    payload_zip.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

                os.replace(payload_tmp, payload_path)
                root_copy = os.path.join(self.base_dir, PAYLOAD_FILENAME)
                if not self._is_same_file(payload_path, root_copy):
                    try:
                        shutil.copy2(payload_path, root_copy)
                    except Exception as e:
                        safe_log(f"⚠️ Aviso ao sincronizar payload na raiz: {e}")
                self.root.after(0, lambda p=payload_path: self.inst_payload_path_var.set(p))

                size_kb = os.path.getsize(payload_path) / 1024.0
                ff_summary = " + ".join(
                    f"{len(v['fastfiles'])} de {GAME_ARCH_LABELS[a]}" for a, v in manifest.get("versions", {}).items()
                ) or str(len(manifest["fastfiles"]))
                safe_log("\n=====================================================================")
                safe_log("🎉 PACOTE DO INSTALADOR GERADO COM SUCESSO!")
                safe_log(f"   Arquivo: {payload_path}")
                safe_log(f"   Cópia sincronizada na raiz: {root_copy}")
                safe_log(f"   Tamanho Total Comprimido: {size_kb:,.1f} KB ({ff_summary} arquivos .FF incluídos)")
                safe_log("   Contém: Arquivos .zone limpos + Textos .STR + StringTable video/subtitles.csv no common.ff!")
                safe_log("=====================================================================")

            except Exception:
                safe_log("\n[ERRO AO EXPORTAR PACOTE]:\n" + traceback.format_exc())
                safe_log("O pacote NÃO foi atualizado.")
            finally:
                if extract_tmp:
                    shutil.rmtree(extract_tmp, ignore_errors=True)
                if os.path.isfile(payload_tmp):
                    try:
                        os.remove(payload_tmp)
                    except OSError:
                        pass
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _sha1_of_file(path, chunk=4 * 1024 * 1024):
        h = hashlib.sha1()
        with open(path, "rb") as f:
            while True:
                block = f.read(chunk)
                if not block:
                    break
                h.update(block)
        return h.hexdigest()

    def _append_log(self, widget, text):
        if widget.winfo_exists():
            widget.insert("end", text + "\n")
            widget.see("end")
