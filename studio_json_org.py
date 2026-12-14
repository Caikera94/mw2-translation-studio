# -*- coding: utf-8 -*-
"""Aba 4: organizar, dividir e unificar o banco .JSON."""
from studio_common import *  # noqa: F401,F403


class JsonOrganizerMixin:
    # =========================================================================
    # LÓGICA DA ABA 4: ORGANIZADOR, DIVISOR E UNIFICADOR DE .JSON
    # =========================================================================
    def org_log(self, msg):
        if self.txt_org_log.winfo_exists():
            self.txt_org_log.insert("end", msg + "\n")
            self.txt_org_log.see("end")

    def open_json_parts_folder(self):
        os.makedirs(self.json_parts_dir, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.json_parts_dir)

    def open_backups_folder(self):
        os.makedirs(self.backups_dir, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.backups_dir)

    def org_browse_json(self):
        path = filedialog.askopenfilename(
            title="Selecione o arquivo .JSON para organizar ou dividir",
            initialdir=self.translated_json_dir,
            filetypes=[("Arquivos JSON", "*.json"), ("Todos os arquivos", "*.*")]
        )
        if not path:
            return
        self.org_json_path_var.set(path)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.org_loaded_data = data
                self.lbl_org_status.config(text=f"Carregado: {os.path.basename(path)} ({len(data):,} linhas)")
                self.txt_org_log.delete("1.0", "end")
                self.org_log(f"✅ Arquivo JSON carregado: {path}")
                self.org_log(f"• Total de chaves na memória da Aba 4: {len(data):,} linhas.")
        except Exception as e:
            messagebox.showerror("Erro ao ler JSON", str(e))

    def org_use_active_global_json(self):
        if not self.global_translations:
            messagebox.showwarning("Banco Vazio", "O banco global 'all_strings_ptbr.json' está vazio no momento.")
            return
        self.org_json_path_var.set(self.global_json_file)
        self.org_loaded_data = dict(self.global_translations)
        self.lbl_org_status.config(
            text=f"Banco Global Ativo carregado ({len(self.org_loaded_data):,} linhas)"
        )
        self.txt_org_log.delete("1.0", "end")
        self.org_log(f"✅ Carregado 'all_strings_ptbr.json' ativo ({len(self.org_loaded_data):,} linhas).")

    def _get_json_group_key(self, key_str):
        k = key_str.strip().strip('"')

        if self.org_sort_mode_var.get() == "strict_prefix":
            prefix = k.split("_")[0] if "_" in k else k
            return (100, prefix, k)

        if k.startswith("VIDSUBTITLES_"):
            return (1, "01_VIDSUBTITLES (Cinemáticas)", k)

        # Campanha do MW2 (2009) na ordem do jogo, com os prefixos reais das chaves de cada .ff e das falas
        # SUBTITLE_* (levantados nos .str extraídos). Antes a lista era a do MW3 (Paris, Praga, Dubai...).
        # Vale o prefixo MAIS LONGO que casar ("FAVELA_ESCAPE_" é Hornet's Nest, não Takedown).
        groups = [
            ("02_ATO1_01_SSDD (S.S.D.D.)", ("TRAINER_", "SUBTITLE_TRAIN_")),
            ("03_ATO1_02_TEAM_PLAYER (roadkill)", ("ROADKILL_", "SUBTITLE_ROADKILL_")),
            ("04_ATO1_03_CLIFFHANGER", ("CLIFFHANGER_", "SUBTITLE_CLIFF_")),
            ("05_ATO1_04_NO_RUSSIAN (airport)", ("AIRPORT_", "SUBTITLE_AIRPORT_")),
            ("06_ATO1_05_TAKEDOWN (favela)", ("FAVELA_", "SUBTITLE_FAVELA_")),
            ("07_ATO2_01_WOLVERINES (invasion)", ("INVASION_", "SUBTITLE_INV_")),
            ("08_ATO2_02_HORNETS_NEST (favela_escape)", ("FAVELA_ESCAPE_", "SUBTITLE_FAVESC_")),
            ("09_ATO2_03_EXODUS (arcadia)", ("ARCADIA_", "SUBTITLE_ARCADIA_", "SUBTITLE_#ARCADIA_")),
            ("10_ATO2_04_THE_ONLY_EASY_DAY (oilrig)", ("OILRIG_", "SUBTITLE_OILRIG_")),
            ("11_ATO2_05_THE_GULAG", ("GULAG_", "SUBTITLE_GULAG_")),
            ("12_ATO2_06_OF_THEIR_OWN_ACCORD (dcburning)", ("DCBURNING_", "SUBTITLE_DCBURN_")),
            ("13_ATO3_01_CONTINGENCY", ("CONTINGENCY_", "SUBTITLE_CONT_", "HELLFIRE_")),
            ("14_ATO3_02_SECOND_SUN (dcemp)", ("DCEMP_", "SUBTITLE_DCEMP_")),
            ("15_ATO3_03_WHISKEY_HOTEL (dc_whitehouse)", ("DC_WHITEHOUSE_", "SUBTITLE_DCWHITE_")),
            ("16_ATO3_04_LOOSE_ENDS (estate)", ("ESTATE_", "SUBTITLE_EST_")),
            ("17_ATO3_05_THE_ENEMY_OF_MY_ENEMY (boneyard)", ("BONEYARD_", "SUBTITLE_BYARD_")),
            ("18_ATO3_06_JUST_LIKE_OLD_TIMES (af_caves)", ("AF_CAVES_", "SUBTITLE_AFCAVES_")),
            ("19_ATO3_07_ENDGAME (af_chase)", ("AF_CHASE_", "SUBTITLE_AFCHASE_")),
            ("20_EPILOGO_MUSEU (ending)", ("CHAR_",)),
            ("21_SPECIAL_OPS", ("SPECIAL_OPS_", "SO_", "SUBTITLE_SO_", "DEADQUOTE_SO_", "CO_HUNTED_", "AC130_",
                                "SUBTITLE_AC130_")),
            ("22_CREDITOS", ("CREDIT_",)),
            ("23_MENUS_E_SISTEMA", ("MENU_", "\"MENU_", "PLATFORM_", "MESSAGEBOX_", "PRESENCE_", "DLC_", "SCRIPT_",
                                    "CGAME_", "EXE_", "GAME_", "KEY_", "NETWORK_", "COOP_", "PATCH_", "PAINTER_",
                                    "NULL_")),
            ("24_ARMAS_PATENTES_E_DICAS", ("WEAPON_", "RANK_", "PMC_", "PERKS_", "CHALLENGE_", "KILLSTREAKS_",
                                           "OBJECTIVES_", "DEADQUOTE_", "SENTRY_", "CLAYMORE_", "ELEVATOR_",
                                           "MINEFIELDS_", "NEW_")),
        ]
        best = None  # (tamanho do prefixo, número do grupo, rótulo)
        for idx, (group_label, prefixes) in enumerate(groups, start=2):
            for p in prefixes:
                if k.startswith(p) and (best is None or len(p) > best[0]):
                    best = (len(p), idx, group_label)
        if best:
            return (best[1], best[2], k)

        first_word = k.split("_")[0] if "_" in k else "OUTROS"
        return (90, f"99_OUTROS ({first_word})", k)

    def org_organize_loaded_json(self):
        if not self.org_loaded_data:
            self.org_use_active_global_json()
        if not self.org_loaded_data:
            return

        sorted_items = sorted(self.org_loaded_data.items(), key=lambda item: self._get_json_group_key(item[0]))
        self.org_loaded_data = dict(sorted_items)

        group_counts = {}
        for k in self.org_loaded_data.keys():
            _, grp_name, _ = self._get_json_group_key(k)
            group_counts[grp_name] = group_counts.get(grp_name, 0) + 1

        self.txt_org_log.delete("1.0", "end")
        self.org_log("======================================================================")
        self.org_log("🗂️ RELATÓRIO DE ORGANIZAÇÃO DO BANCO .JSON")
        self.org_log(f"• Total de linhas organizadas: {len(self.org_loaded_data):,}")
        self.org_log("======================================================================\n")
        for grp, count in group_counts.items():
            self.org_log(f"  • {grp:<50} : {count:>5} linhas")

    def org_save_organized_single_json(self):
        self.org_organize_loaded_json()
        if not self.org_loaded_data:
            return
        out_path = filedialog.asksaveasfilename(
            title="Salvar JSON Único Organizado",
            initialdir=self.translated_json_dir,
            defaultextension=".json",
            initialfile="all_strings_ptbr_organizado.json",
            filetypes=[("Arquivos JSON", "*.json")]
        )
        if not out_path:
            return
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(self.org_loaded_data, f, ensure_ascii=False, indent=2)
        self.org_log(f"\n💾 [SALVO] Arquivo organizado salvo em:\n   {out_path}")
        messagebox.showinfo("Sucesso", f"Arquivo JSON organizado salvo em:\n{out_path}")

    def org_split_json_into_parts(self):
        self.org_organize_loaded_json()
        if not self.org_loaded_data:
            return

        chunk_size = max(1, int(self.org_lines_per_file_var.get()))
        os.makedirs(self.json_parts_dir, exist_ok=True)

        out_dir = filedialog.askdirectory(
            title="Escolha a pasta onde as partes (.json) serão salvas",
            initialdir=self.json_parts_dir
        )
        if not out_dir:
            return

        items = list(self.org_loaded_data.items())
        total_items = len(items)
        total_parts = (total_items + chunk_size - 1) // chunk_size
        base_name = os.path.splitext(os.path.basename(self.org_json_path_var.get() or "all_strings_ptbr"))[0]

        self.org_log("\n======================================================================")
        self.org_log(f"✂️ DIVIDINDO EM {total_parts} PARTES ({chunk_size} linhas por arquivo)")
        self.org_log(f"   Pasta de destino: {out_dir}")
        self.org_log("======================================================================")

        for idx in range(total_parts):
            start = idx * chunk_size
            end = min(start + chunk_size, total_items)
            chunk_dict = dict(items[start:end])
            part_filename = f"{base_name}_parte_{idx + 1:02d}_de_{total_parts:02d}.json"
            part_path = os.path.join(out_dir, part_filename)
            with open(part_path, "w", encoding="utf-8") as f:
                json.dump(chunk_dict, f, ensure_ascii=False, indent=2)
            self.org_log(f"  ✅ [{idx + 1:02d}/{total_parts:02d}] {part_filename} ({len(chunk_dict)} linhas)")

        messagebox.showinfo(
            "Divisão Concluída",
            f"O arquivo JSON foi organizado e dividido em {total_parts} partes na pasta:\n{out_dir}"
        )

    def org_merge_json_parts(self):
        paths = filedialog.askopenfilenames(
            title="Selecione TODAS as partes (.json) para unificar no Studio",
            initialdir=self.json_parts_dir if os.path.isdir(self.json_parts_dir) else self.translated_json_dir,
            filetypes=[("Arquivos JSON", "*.json")]
        )
        if not paths:
            return

        merged_dict = {}
        self.txt_org_log.delete("1.0", "end")
        self.org_log("======================================================================")
        self.org_log(f"🔗 UNIFICANDO {len(paths)} ARQUIVOS .JSON")
        self.org_log("======================================================================\n")

        for p in sorted(list(paths)):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    part_data = json.load(f)
                if not isinstance(part_data, dict):
                    self.org_log(f"  ❌ Ignorado: {os.path.basename(p)} (não é um banco {{ chave: texto }})")
                    continue
                # Só valores de texto: um pacote do LQA ou o arquivo de origens selecionado por engano
                # colocaria objetos no banco e quebraria o Studio
                valid = {str(k): v for k, v in part_data.items() if isinstance(v, str)}
                skipped = len(part_data) - len(valid)
                if not valid:
                    self.org_log(f"  ❌ Ignorado: {os.path.basename(p)} (nenhuma linha de tradução; "
                                 "parece um pacote do LQA ou outro tipo de arquivo)")
                    continue
                merged_dict.update(valid)
                note = f" — {skipped} entrada(s) que não são texto foram ignoradas" if skipped else ""
                self.org_log(f"  + Lido: {os.path.basename(p)} ({len(valid):,} linhas){note}")
            except Exception as e:
                self.org_log(f"  ❌ Erro em {os.path.basename(p)}: {e}")

        if not merged_dict:
            messagebox.showwarning(
                "Nada para Unificar",
                "Nenhum dos arquivos selecionados tem linhas de tradução no formato { chave: texto }."
            )
            return

        save_path = filedialog.asksaveasfilename(
            title="Salvar Banco JSON Unificado",
            initialdir=self.translated_json_dir,
            defaultextension=".json",
            initialfile="all_strings_ptbr.json",
            filetypes=[("Arquivos JSON", "*.json")]
        )
        if not save_path:
            return

        self._commit_current_row()
        self._commit_current_csv_row()
        self._create_rotating_backup()

        # Mescla (não substitui): chaves que não estão nas partes selecionadas continuam no banco global
        new_keys = sum(1 for k in merged_dict if k not in self.global_translations)
        changed_keys = sum(
            1 for k, v in merged_dict.items()
            if k in self.global_translations and self.global_translations[k] != v
        )
        self.global_translations.update(merged_dict)

        out_data = self.global_translations if self._is_same_file(save_path, self.global_json_file) else merged_dict
        with open(save_path, "w", encoding="utf-8") as f:
            json.dump(out_data, f, ensure_ascii=False, indent=2)

        self.org_loaded_data = dict(merged_dict)
        self.org_log(f"• Chaves novas: {new_keys:,} | Chaves alteradas: {changed_keys:,} | "
                     f"Total no banco global: {len(self.global_translations):,}")
        if self.current_ff_name:
            for fname, info in self.current_str_files.items():
                for r_id in info["order"]:
                    if r_id in self.global_translations:
                        info["entries"][r_id]["pt"] = self.global_translations[r_id]
            self._refresh_str_editor_from_data()

        self.sync_csv_with_global_json(show_msg=False)
        self._save_config_and_memory()
        self.refresh_strings_table()
        self._init_lqa_tab()

        self.org_log(f"\n🎉 UNIFICAÇÃO CONCLUÍDA! Total consolidado: {len(merged_dict):,} linhas.")
        messagebox.showinfo(
            "Unificação Concluída",
            f"Foram unificadas {len(merged_dict):,} linhas com sucesso em:\n{save_path}\n\n"
            "As Abas 1 (.STR), 2 (Vídeos .CSV) e 5 (LQA) já foram sincronizadas automaticamente!"
        )

    # =========================================================================
    # REPARADOR AUTOMÁTICO DO BANCO JSON (SÓ QUANDO CLICADO)
    # =========================================================================
    def repair_existing_global_json(self):
        if not self.global_translations:
            messagebox.showinfo("Banco Vazio", "O banco JSON global ainda não possui traduções carregadas.")
            return

        if not messagebox.askyesno(
            "Confirmar Reparo Global pelo Dicionário",
            "Esta ação aplicará as regras de limpeza de tags e padronização do 'mw2_dicionario.py' sobre o banco JSON.\n\n"
            "Um backup automático será criado antes. Deseja continuar?"
        ):
            return

        self._commit_current_row()
        self._commit_current_csv_row()

        # Só as regras de limpeza do dicionário. As substituições por chave (DEEP_KEY_OVERRIDES) vieram do
        # projeto do MW3 e trocariam linhas do MW2 (ex.: MENU_*) por textos do MW3.
        changes = {}
        for ref_id, pt_val in self.global_translations.items():
            if not isinstance(pt_val, str):
                continue
            new_pt = self._post_clean_text(pt_val, ref_id=ref_id, apply_overrides=False)
            if new_pt != pt_val:
                changes[ref_id] = new_pt

        protected = [r for r in changes if self._is_protected(r)]
        if protected:
            resp = messagebox.askyesnocancel(
                "Linhas Protegidas",
                f"O reparo alteraria {len(changes)} linha(s); {len(protected)} delas são traduções oficiais do CR, "
                "manuais ou revisadas.\n\n• SIM: reparar também essas linhas\n• NÃO: reparar só as demais"
            )
            if resp is None:
                return
            if not resp:
                for r in protected:
                    changes.pop(r, None)

        self._create_rotating_backup()
        if changes:
            self._push_bulk_undo(
                "Reparo do Banco JSON", {f"reparo||{r}": self.global_translations[r] for r in changes})
        fixed_count = 0
        examples = []
        for ref_id, new_pt in changes.items():
            orig_pt = self.global_translations[ref_id]
            self.global_translations[ref_id] = new_pt
            fixed_count += 1
            if len(examples) < 12:
                examples.append(f"• [{ref_id}]\n  Antes: {orig_pt}\n  Depois: {new_pt}")
        if changes:
            self._propagate_refs_to_csv(changes.keys())

        if self.current_ff_name:
            for fname, info in self.current_str_files.items():
                for r_id in info["order"]:
                    if r_id in self.global_translations:
                        info["entries"][r_id]["pt"] = self.global_translations[r_id]
            self._refresh_str_editor_from_data()

        self.sync_csv_with_global_json(show_msg=False)
        self._save_config_and_memory()
        self.refresh_strings_table()

        if fixed_count > 0:
            sample_txt = "\n\n".join(examples)
            messagebox.showinfo(
                "Reparo Concluído!",
                f"Foram reparadas e padronizadas {fixed_count} linhas no seu 'all_strings_ptbr.json'!\n\n"
                f"Exemplos de correções aplicadas:\n{sample_txt}\n\n"
                "Para voltar atrás, use '↩️ Desfazer Ação em Lote' (Ctrl+Shift+Z)."
            )
        else:
            messagebox.showinfo(
                "Tudo 100% Limpo!",
                "Nenhuma linha precisou de reparo no seu banco JSON!"
            )
