# -*- coding: utf-8 -*-
"""Aba 5: exportação/importação de revisão externa (LQA)."""
from studio_common import *  # noqa: F401,F403


class LqaMixin:
        
    # =========================================================================
    # LÓGICA DA ABA 5: GERENCIADOR DE REVISÃO EXTERNA (LQA)
    # =========================================================================
    def _lqa_log(self, msg):
        if self.txt_lqa_log.winfo_exists():
            self.txt_lqa_log.insert("end", msg + "\n")
            self.txt_lqa_log.see("end")

    def open_lqa_folder(self):
        os.makedirs(self.revisao_lqa_dir, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.revisao_lqa_dir)

    def _init_lqa_tab(self):
        self.lqa_all_strs_meta.clear()
        ff_set = set()

        if os.path.isdir(self.extracted_str_dir):
            for ff_name in sorted(os.listdir(self.extracted_str_dir)):
                ff_dir = os.path.join(self.extracted_str_dir, ff_name)
                if not os.path.isdir(ff_dir) or not is_singleplayer_ff(ff_name):
                    continue  # o multiplayer não é traduzido
                for fname in sorted(os.listdir(ff_dir)):
                    if not fname.lower().endswith(".str"):
                        continue
                    full_p = os.path.join(ff_dir, fname)
                    order, _ = self._parse_str_file_entries(full_p)
                    if not order:
                        continue
                    pt_cnt = sum(1 for r in order if self.global_translations.get(r, "").strip())
                    ff_set.add(ff_name)
                    self.lqa_all_strs_meta.append({
                        "iid": f"{ff_name}||{fname}",
                        "ff_name": ff_name,
                        "str_name": fname,
                        "path": full_p,
                        "total": len(order),
                        "pt_cnt": pt_cnt
                    })

        if hasattr(self, "lqa_ff_combo"):
            self.lqa_ff_combo["values"] = ["Todos"] + sorted(ff_set)
            if self.lqa_ff_filter_var.get() not in self.lqa_ff_combo["values"]:
                self.lqa_ff_filter_var.set("Todos")
            self.refresh_lqa_str_tree()

    def _update_lqa_checked_label(self):
        cnt = len(self.lqa_checked_strs)
        self.lbl_lqa_checked.config(text=f"{cnt} arquivo(s) .str marcado(s)")

    def refresh_lqa_str_tree(self):
        if not hasattr(self, "lqa_tree"):
            return
        self.lqa_tree.delete(*self.lqa_tree.get_children())
        ff_filter = self.lqa_ff_filter_var.get()
        query = self.lqa_search_var.get().lower().strip()

        valid_iids = {m["iid"] for m in self.lqa_all_strs_meta}
        self.lqa_checked_strs.intersection_update(valid_iids)

        for item in self.lqa_all_strs_meta:
            if ff_filter != "Todos" and item["ff_name"] != ff_filter:
                continue
            if query and (query not in item["ff_name"].lower() and query not in item["str_name"].lower()):
                continue

            iid = item["iid"]
            chk = "☑" if iid in self.lqa_checked_strs else "☐"
            pct = (item["pt_cnt"] / item["total"] * 100.0) if item["total"] > 0 else 0.0
            pt_str = f"{item['pt_cnt']}/{item['total']} ({pct:.0f}%)"

            self.lqa_tree.insert(
                "", "end", iid=iid,
                values=(chk, f"{item['ff_name']}.ff", item["str_name"], item["total"], pt_str)
            )

        self._update_lqa_checked_label()

    def on_lqa_tree_click(self, event):
        region = self.lqa_tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        col = self.lqa_tree.identify_column(event.x)
        row_id = self.lqa_tree.identify_row(event.y)
        if not row_id or col != "#1":
            return

        if row_id in self.lqa_checked_strs:
            self.lqa_checked_strs.remove(row_id)
            mark = "☐"
        else:
            self.lqa_checked_strs.add(row_id)
            mark = "☑"

        vals = list(self.lqa_tree.item(row_id, "values"))
        vals[0] = mark
        self.lqa_tree.item(row_id, values=vals)
        self._update_lqa_checked_label()
        return "break"

    def lqa_check_all_visible(self):
        for iid in self.lqa_tree.get_children():
            self.lqa_checked_strs.add(iid)
            vals = list(self.lqa_tree.item(iid, "values"))
            vals[0] = "☑"
            self.lqa_tree.item(iid, values=vals)
        self._update_lqa_checked_label()

    def lqa_uncheck_all(self):
        self.lqa_checked_strs.clear()
        for iid in self.lqa_tree.get_children():
            vals = list(self.lqa_tree.item(iid, "values"))
            vals[0] = "☐"
            self.lqa_tree.item(iid, values=vals)
        self._update_lqa_checked_label()

    def lqa_check_highlighted(self):
        sel = self.lqa_tree.selection()
        if not sel:
            messagebox.showinfo("Aviso", "Selecione um ou mais arquivos .str na lista com Shift ou Ctrl primeiro!")
            return
        for iid in sel:
            self.lqa_checked_strs.add(iid)
            vals = list(self.lqa_tree.item(iid, "values"))
            vals[0] = "☑"
            self.lqa_tree.item(iid, values=vals)
        self._update_lqa_checked_label()

    def _build_lqa_json_package_for_items(self, selected_meta_items):
        entries_dict = {}
        for meta in selected_meta_items:
            ff_name = meta["ff_name"]
            str_name = meta["str_name"]
            order, entries = self._parse_str_file_entries(meta["path"])
            for ref_id in order:
                en_txt = entries[ref_id]["en"]
                pt_txt = self.global_translations.get(ref_id, "").strip()
                entries_dict[ref_id] = {
                    "ff": ff_name,
                    "str": str_name,
                    "en": en_txt,
                    "pt": pt_txt,
                    "orig_pt": pt_txt,
                    "reviewed": False
                }

        pkg = {
            "meta": {
                "format": "mw2_lqa_package_v1",
                "project": "Call of Duty: Modern Warfare 2 (2009) - Tradução PT-BR",
                "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "str_files_count": len(selected_meta_items),
                "total_entries": len(entries_dict),
            },
            "entries": entries_dict
        }
        return pkg

    def lqa_export_selected_strs(self):
        self._commit_current_row()
        self._commit_current_csv_row()

        target_iids = sorted(self.lqa_checked_strs)
        if not target_iids:
            sel = self.lqa_tree.selection()
            if sel and messagebox.askyesno(
                "Exportar Destacados?",
                f"Nenhuma caixinha ☑ foi marcada, mas você destacou {len(sel)} arquivo(s) .str.\nDeseja exportar estes arquivos destacados?"
            ):
                target_iids = list(sel)
            else:
                messagebox.showwarning(
                    "Nenhum .STR Marcado",
                    "Marque as caixinhas ☑ nos arquivos .str que deseja exportar para revisão!"
                )
                return

        meta_map = {m["iid"]: m for m in self.lqa_all_strs_meta}
        selected_items = [meta_map[iid] for iid in target_iids if iid in meta_map]
        if not selected_items:
            return

        os.makedirs(self.revisao_lqa_dir, exist_ok=True)
        mode = self.lqa_export_mode_var.get()

        self.txt_lqa_log.delete("1.0", "end")
        self._lqa_log("======================================================================")
        self._lqa_log(f"📤 EXPORTANDO PACOTE DE REVISÃO (.JSON) — {len(selected_items)} arquivo(s) .STR")
        self._lqa_log("======================================================================\n")

        if mode == "single":
            default_name = (
                f"Revisao_{selected_items[0]['ff_name']}_{os.path.splitext(selected_items[0]['str_name'])[0]}.json"
                if len(selected_items) == 1
                else f"Pacote_Revisao_MW2_{len(selected_items)}_arquivos_str.json"
            )
            out_path = filedialog.asksaveasfilename(
                title="Salvar Pacote .JSON para o MW2 Revisor App",
                initialdir=self.revisao_lqa_dir,
                initialfile=default_name,
                defaultextension=".json",
                filetypes=[("Arquivo JSON de Revisão", "*.json")]
            )
            if not out_path:
                return

            pkg = self._build_lqa_json_package_for_items(selected_items)
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(pkg, f, ensure_ascii=False, indent=2)

            total_l = pkg["meta"]["total_entries"]
            self._lqa_log(f"✅ Arquivo .JSON único gerado com sucesso:\n   {out_path}")
            self._lqa_log(f"• Total de linhas exportadas (Inglês + Português): {total_l:,}")
            self._lqa_log("\n👉 Envie este arquivo .JSON junto com o 'MW2_Revisor_PTBR.exe' para o seu revisor!")
            messagebox.showinfo(
                "Exportação Concluída",
                f"Pacote de revisão gerado com {total_l:,} linhas!\n\nArquivo salvo em:\n{out_path}"
            )
        else:
            out_dir = filedialog.askdirectory(
                title="Selecione a pasta para salvar os arquivos .JSON individuais de cada .STR",
                initialdir=self.revisao_lqa_dir
            )
            if not out_dir:
                return

            total_exported_files = 0
            total_exported_lines = 0
            for meta in selected_items:
                pkg = self._build_lqa_json_package_for_items([meta])
                cnt = pkg["meta"]["total_entries"]
                if cnt == 0:
                    continue
                base_str = os.path.splitext(meta["str_name"])[0]
                fname = f"Revisao_{meta['ff_name']}__{base_str}.json"
                fpath = os.path.join(out_dir, fname)
                with open(fpath, "w", encoding="utf-8") as f:
                    json.dump(pkg, f, ensure_ascii=False, indent=2)
                total_exported_files += 1
                total_exported_lines += cnt
                self._lqa_log(f"  ✅ Gerado: {fname} ({cnt} linhas)")

            self._lqa_log(f"\n🎉 Exportados {total_exported_files} arquivos .JSON ({total_exported_lines:,} linhas) em:\n   {out_dir}")
            messagebox.showinfo(
                "Exportação em Lote Concluída",
                f"Foram gerados {total_exported_files} arquivos .JSON individuais na pasta:\n{out_dir}"
            )

    def lqa_analyze_revised_json_files(self):
        paths = filedialog.askopenfilenames(
            title="Selecione o(s) arquivo(s) .JSON devolvidos pelos revisores",
            initialdir=self.revisao_lqa_dir if os.path.isdir(self.revisao_lqa_dir) else self.base_dir,
            filetypes=[("Arquivos JSON de Revisão", "*.json")]
        )
        if not paths:
            return

        self.lqa_pending_import_changes.clear()
        self.txt_lqa_log.delete("1.0", "end")
        self._lqa_log("======================================================================")
        self._lqa_log(f"🔍 ANALISANDO {len(paths)} ARQUIVO(S) DE REVISÃO RECEBIDO(S)")
        self._lqa_log("======================================================================\n")

        total_read = 0
        total_reviewed_flag = 0

        for p in paths:
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                self._lqa_log(f"❌ Erro ao ler '{os.path.basename(p)}': {e}")
                continue

            reviewer = "Revisor"
            if isinstance(data, dict) and "entries" in data and isinstance(data["entries"], dict):
                meta = data.get("meta", {})
                reviewer = meta.get("reviewer", "Revisor")
                entries_map = data["entries"]
            elif isinstance(data, dict):
                entries_map = data
            else:
                continue

            file_changes = 0
            for ref_id, info in entries_map.items():
                total_read += 1
                if isinstance(info, dict):
                    new_pt = str(info.get("pt", "")).strip()
                    str_name = info.get("str", "")
                    if info.get("reviewed"):
                        total_reviewed_flag += 1
                elif isinstance(info, str):
                    new_pt = info.strip()
                    str_name = ""
                else:
                    continue

                if not new_pt:
                    continue
                # Mesmo formato gravado na aplicação (quebras de linha reais -> "\n" literal do .str)
                new_pt = new_pt.replace("\r\n", "\\n").replace("\n", "\\n").strip()

                curr_global_pt = self.global_translations.get(ref_id, "").strip()
                if new_pt != curr_global_pt:
                    self.lqa_pending_import_changes[ref_id] = {
                        "old_pt": curr_global_pt,
                        "new_pt": new_pt,
                        "reviewer": reviewer,
                        "str": str_name,
                        "source_file": os.path.basename(p)
                    }
                    file_changes += 1

            self._lqa_log(
                f"📄 Arquivo: {os.path.basename(p)} (Revisor: {reviewer}) ➔ {file_changes} alteração(ões) detectada(s)."
            )

        num_changes = len(self.lqa_pending_import_changes)
        self._lqa_log("\n----------------------------------------------------------------------")
        self._lqa_log("📊 RESUMO DA ANÁLISE:")
        self._lqa_log(f"   • Total de linhas verificadas nos arquivos: {total_read:,}")
        self._lqa_log(f"   • Linhas marcadas como confirmadas pelo revisor: {total_reviewed_flag:,}")
        self._lqa_log(f"   • Linhas com TEXTO MODIFICADO (Prontas para atualizar): {num_changes:,}")
        self._lqa_log("----------------------------------------------------------------------\n")

        if num_changes > 0:
            self.btn_lqa_apply.config(
                text=f"✅ 2. Aplicar Correções no Banco Global ({num_changes} alterações)",
                state="normal"
            )
            for idx, (ref_id, chg) in enumerate(self.lqa_pending_import_changes.items(), start=1):
                if idx <= 250:
                    self._lqa_log(f"[{idx:03d}] Chave: {ref_id} ({chg['str']}) — por {chg['reviewer']}")
                    self._lqa_log(f"      ❌ Antes : {chg['old_pt']}")
                    self._lqa_log(f"      ✅ Depois: {chg['new_pt']}\n")
            if num_changes > 250:
                self._lqa_log(f"... e mais {num_changes - 250} alterações prontas para aplicação.")
        else:
            self.btn_lqa_apply.config(
                text="✅ 2. Aplicar Correções no Banco Global (0 pendentes)",
                state="disabled"
            )
            self._lqa_log("ℹ️ Nenhuma diferença de texto foi encontrada em relação ao seu 'all_strings_ptbr.json' atual.")

    def lqa_apply_pending_changes(self):
        if not self.lqa_pending_import_changes:
            return

        num_changes = len(self.lqa_pending_import_changes)
        if not messagebox.askyesno(
            "Confirmar Importação da Revisão",
            f"Deseja aplicar as {num_changes} correções revisadas diretamente no seu banco global 'all_strings_ptbr.json'?\n\n"
            "• Um backup automático será salvo em 'translation/backups' antes da atualização."
        ):
            return

        self._commit_current_row()
        self._commit_current_csv_row()
        # Linhas editadas DEPOIS da análise: aplicar a revisão apagaria essa edição mais nova sem aviso
        changes = dict(self.lqa_pending_import_changes)
        edited_after = [r for r, chg in changes.items()
                        if self.global_translations.get(r, "").strip() != chg["old_pt"]]
        if edited_after:
            resp = messagebox.askyesnocancel(
                "Linhas Alteradas Depois da Análise",
                f"{len(edited_after)} linha(s) foram editadas depois da análise da revisão "
                f"(ex.: {edited_after[0]}).\n\n"
                "• SIM: aplicar a revisão também nelas (substitui a sua edição)\n"
                "• NÃO: manter a sua edição e pular essas linhas"
            )
            if resp is None:
                return
            if not resp:
                for r in edited_after:
                    changes.pop(r, None)
        if not changes:
            return

        self._create_rotating_backup()
        self._push_bulk_undo(
            "Importação da Revisão (LQA)",
            {f"{chg.get('str') or 'lqa'}||{r}": self.global_translations.get(r, "") for r, chg in changes.items()})

        applied = 0
        for ref_id, chg in changes.items():
            # Preserva 100% a edição feita na revisão, sem sobrescrever pelo dicionário estático
            cleaned_pt = chg["new_pt"].replace("\r\n", "\\n").replace("\n", "\\n").strip()
            self.global_translations[ref_id] = cleaned_pt
            self._set_origin(ref_id, "revisor", reviewed=True)
            if ref_id.startswith("VIDSUBTITLES_"):
                self.csv_custom_pt_map[ref_id] = self._sanitize_csv_subtitle_text(cleaned_pt)
            applied += 1

        if self.current_ff_name:
            for fname, info in self.current_str_files.items():
                for r_id in info["order"]:
                    if r_id in self.global_translations:
                        info["entries"][r_id]["pt"] = self.global_translations[r_id]
            self._refresh_str_editor_from_data()

        self._propagate_refs_to_csv(changes.keys())
        saved_ok = self._save_config_and_memory(commit=False)
        self.refresh_strings_table()
        self._init_lqa_tab()

        self.lqa_pending_import_changes.clear()
        self.btn_lqa_apply.config(
            text="✅ 2. Aplicar Correções no Banco Global (0 pendentes)",
            state="disabled"
        )

        self._lqa_log("\n======================================================================")
        self._lqa_log(f"🎉 SUCESSO! {applied} correções foram aplicadas no 'all_strings_ptbr.json'!")
        self._lqa_log("   As Abas 1 (.STR) e 2 (Vídeos .CSV) já estão 100% sincronizadas.")
        self._lqa_log("======================================================================")

        if not saved_ok:
            messagebox.showerror(
                "Erro ao Salvar",
                f"As {applied} correções foram aplicadas na memória, mas o banco JSON NÃO pôde ser gravado:\n"
                f"{getattr(self, '_last_save_error', '')}"
            )
            return
        messagebox.showinfo(
            "Revisão Importada com Sucesso!",
            f"As {applied} correções foram aplicadas no banco global e sincronizadas com as Abas 1 e 2!\n\n"
            "Para voltar atrás, use '↩️ Desfazer Ação em Lote' (Ctrl+Shift+Z)."
        )
