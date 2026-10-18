"""Testes de `nucleo/anexos.py` — a triagem dos anexos de imagem de um email.

Documentam o comportamento atual do módulo, sem rede nem base de dados: as
duas funções públicas são puras e trabalham sobre dicionários no formato do
Graph, por isso não é preciso nenhum mock.
"""

from __future__ import annotations

import unittest

from nucleo import anexos

FILE = "#microsoft.graph.fileAttachment"
ITEM = "#microsoft.graph.itemAttachment"


def _anexo(nome: str = "a.jpg", tipo: str = "image/jpeg", tamanho: int = 1000,
           **extra) -> dict:
    return {"@odata.type": FILE, "name": nome, "contentType": tipo,
            "size": tamanho, **extra}


class ConstantesTests(unittest.TestCase):
    def test_tipos_suportados(self) -> None:
        self.assertEqual(anexos._TIPOS_IMAGEM_SUPORTADOS,
                         {"image/jpeg", "image/png", "image/gif", "image/webp"})

    def test_limites(self) -> None:
        self.assertEqual(anexos._TAMANHO_MAX_ANEXO, 5 * 1024 * 1024)
        self.assertEqual(anexos._MAX_IMAGENS_POR_EMAIL, 4)


class SelecionarAnexosDeImagemTests(unittest.TestCase):
    def test_lista_vazia(self) -> None:
        self.assertEqual(anexos.selecionar_anexos_de_imagem([]), ([], []))

    def test_devolve_um_tuplo_de_duas_listas(self) -> None:
        resultado = anexos.selecionar_anexos_de_imagem([_anexo()])
        self.assertIsInstance(resultado, tuple)
        self.assertEqual(len(resultado), 2)

    def test_imagem_valida_e_candidata(self) -> None:
        a = _anexo()
        imagens, ignorados = anexos.selecionar_anexos_de_imagem([a])
        self.assertEqual(imagens, [a])
        self.assertIs(imagens[0], a)
        self.assertEqual(ignorados, [])

    def test_todos_os_tipos_suportados_sao_aceites(self) -> None:
        for tipo in ("image/jpeg", "image/png", "image/gif", "image/webp"):
            with self.subTest(tipo=tipo):
                a = _anexo(tipo=tipo)
                self.assertEqual(anexos.selecionar_anexos_de_imagem([a]),
                                 ([a], []))

    def test_tipos_nao_suportados_vao_para_ignorados(self) -> None:
        for tipo in ("application/pdf", "video/mp4", "image/bmp",
                     "image/svg+xml", "text/plain"):
            with self.subTest(tipo=tipo):
                a = _anexo(tipo=tipo)
                self.assertEqual(anexos.selecionar_anexos_de_imagem([a]),
                                 ([], [a]))

    def test_tipo_e_comparado_sem_normalizar_maiusculas(self) -> None:
        a = _anexo(tipo="image/JPEG")
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], [a]))

    def test_sem_content_type_vai_para_ignorados(self) -> None:
        a = {"@odata.type": FILE, "name": "x", "size": 10}
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], [a]))

    def test_content_type_nulo_vai_para_ignorados(self) -> None:
        a = _anexo(tipo=None)
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], [a]))

    def test_tamanho_no_limite_e_aceite(self) -> None:
        a = _anexo(tamanho=5 * 1024 * 1024)
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([a], []))

    def test_tamanho_acima_do_limite_e_ignorado(self) -> None:
        a = _anexo(tamanho=5 * 1024 * 1024 + 1)
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], [a]))

    def test_tamanho_minimo_de_um_byte_e_aceite(self) -> None:
        a = _anexo(tamanho=1)
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([a], []))

    def test_tamanho_zero_nulo_ou_em_falta_e_ignorado(self) -> None:
        sem_tamanho = {"@odata.type": FILE, "contentType": "image/png"}
        for a in (_anexo(tamanho=0), _anexo(tamanho=None), sem_tamanho):
            with self.subTest(anexo=a):
                self.assertEqual(anexos.selecionar_anexos_de_imagem([a]),
                                 ([], [a]))

    def test_tamanho_negativo_e_ignorado(self) -> None:
        a = _anexo(tamanho=-1)
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], [a]))

    def test_item_attachment_fica_de_fora_sem_ser_ignorado(self) -> None:
        a = {"@odata.type": ITEM, "name": "reencaminhado",
             "contentType": "image/png", "size": 10}
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], []))

    def test_sem_odata_type_fica_de_fora_sem_ser_ignorado(self) -> None:
        a = {"name": "x", "contentType": "image/png", "size": 10}
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], []))

    def test_odata_type_nulo_fica_de_fora_sem_ser_ignorado(self) -> None:
        a = {"@odata.type": None, "contentType": "image/png", "size": 10}
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], []))

    def test_odata_type_so_precisa_de_terminar_em_file_attachment(self) -> None:
        a = _anexo()
        a["@odata.type"] = "fileAttachment"
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([a], []))

    def test_inline_fica_de_fora_sem_ser_ignorado(self) -> None:
        logo = _anexo(nome="logo.png", tipo="image/png", isInline=True)
        self.assertEqual(anexos.selecionar_anexos_de_imagem([logo]), ([], []))

    def test_inline_que_nao_e_imagem_tambem_nao_e_ignorado(self) -> None:
        a = _anexo(tipo="application/pdf", isInline=True)
        self.assertEqual(anexos.selecionar_anexos_de_imagem([a]), ([], []))

    def test_is_inline_falso_ou_nulo_nao_exclui(self) -> None:
        for valor in (False, None):
            with self.subTest(valor=valor):
                a = _anexo(isInline=valor)
                self.assertEqual(anexos.selecionar_anexos_de_imagem([a]),
                                 ([a], []))

    def test_mantem_a_ordem_de_chegada_em_cada_lista(self) -> None:
        i1 = _anexo("1.jpg")
        pdf = _anexo("doc.pdf", "application/pdf")
        i2 = _anexo("2.png", "image/png")
        video = _anexo("v.mp4", "video/mp4")
        imagens, ignorados = anexos.selecionar_anexos_de_imagem(
            [i1, pdf, i2, video])
        self.assertEqual(imagens, [i1, i2])
        self.assertEqual(ignorados, [pdf, video])

    def test_imagens_limitadas_a_quatro_por_email(self) -> None:
        todas = [_anexo(f"{n}.jpg") for n in range(6)]
        imagens, ignorados = anexos.selecionar_anexos_de_imagem(todas)
        self.assertEqual(imagens, todas[:4])
        # As que excedem o limite são cortadas sem passarem a "ignorados".
        self.assertEqual(ignorados, [])

    def test_exatamente_quatro_imagens_ficam_todas(self) -> None:
        todas = [_anexo(f"{n}.jpg") for n in range(4)]
        self.assertEqual(anexos.selecionar_anexos_de_imagem(todas),
                         (todas, []))

    def test_o_limite_nao_corta_os_ignorados(self) -> None:
        imagens_in = [_anexo(f"{n}.jpg") for n in range(5)]
        pdfs = [_anexo(f"{n}.pdf", "application/pdf") for n in range(5)]
        imagens, ignorados = anexos.selecionar_anexos_de_imagem(
            imagens_in + pdfs)
        self.assertEqual(len(imagens), 4)
        self.assertEqual(ignorados, pdfs)

    def test_nao_altera_a_lista_de_entrada(self) -> None:
        entrada = [_anexo("1.jpg"), _anexo("2.pdf", "application/pdf")]
        copia = list(entrada)
        anexos.selecionar_anexos_de_imagem(entrada)
        self.assertEqual(entrada, copia)

    def test_um_anexo_mau_nao_impede_os_outros(self) -> None:
        bom = _anexo("bom.jpg")
        mau = {"@odata.type": FILE}
        imagens, ignorados = anexos.selecionar_anexos_de_imagem([mau, bom])
        self.assertEqual(imagens, [bom])
        self.assertEqual(ignorados, [mau])


class NotaAnexosIgnoradosTests(unittest.TestCase):
    def test_lista_vazia_devolve_string_vazia(self) -> None:
        self.assertEqual(anexos.nota_anexos_ignorados([]), "")

    def test_nulo_devolve_string_vazia(self) -> None:
        self.assertEqual(anexos.nota_anexos_ignorados(None), "")

    def test_um_ficheiro_nao_video(self) -> None:
        nota = anexos.nota_anexos_ignorados(
            [{"name": "fatura.pdf", "contentType": "application/pdf"}])
        self.assertEqual(
            nota,
            "\n\nO cliente também anexou 1 outro(s) ficheiro(s) "
            "que não foi possível processar automaticamente (fatura.pdf). "
            "Trata isto como se não tivesse chegado prova nenhuma.")

    def test_video_tem_nota_propria_e_nao_menciona_outros(self) -> None:
        nota = anexos.nota_anexos_ignorados(
            [{"name": "v.mp4", "contentType": "video/mp4"}])
        self.assertTrue(nota.startswith("\n\nO cliente anexou vídeo"))
        self.assertIn("nunca consegue", nota)
        self.assertIn("fotografias ou capturas de ecrã", nota)
        self.assertNotIn("outro(s)", nota)
        # O nome do vídeo não é listado.
        self.assertNotIn("v.mp4", nota)

    def test_varios_videos_dao_uma_so_nota(self) -> None:
        um = anexos.nota_anexos_ignorados(
            [{"name": "a.mp4", "contentType": "video/mp4"}])
        dois = anexos.nota_anexos_ignorados(
            [{"name": "a.mp4", "contentType": "video/mp4"},
             {"name": "b.mov", "contentType": "video/quicktime"}])
        self.assertEqual(um, dois)

    def test_qualquer_subtipo_de_video_conta(self) -> None:
        for tipo in ("video/mp4", "video/quicktime", "video/x-msvideo"):
            with self.subTest(tipo=tipo):
                nota = anexos.nota_anexos_ignorados(
                    [{"name": "v", "contentType": tipo}])
                self.assertIn("O cliente anexou vídeo", nota)
                self.assertNotIn("outro(s)", nota)

    def test_video_e_outros_juntam_as_duas_notas_video_primeiro(self) -> None:
        nota = anexos.nota_anexos_ignorados(
            [{"name": "doc.pdf", "contentType": "application/pdf"},
             {"name": "v.mp4", "contentType": "video/mp4"}])
        self.assertTrue(nota.startswith("\n\nO cliente anexou vídeo"))
        self.assertLess(nota.index("O cliente anexou vídeo"),
                        nota.index("O cliente também anexou"))
        # O vídeo não entra na contagem nem na lista de nomes dos outros.
        self.assertIn("anexou 1 outro(s)", nota)
        self.assertIn("(doc.pdf)", nota)
        self.assertNotIn("v.mp4", nota)

    def test_so_os_tres_primeiros_nomes_mas_a_contagem_e_total(self) -> None:
        outros = [{"name": f"f{n}.pdf", "contentType": "application/pdf"}
                  for n in range(5)]
        nota = anexos.nota_anexos_ignorados(outros)
        self.assertIn("anexou 5 outro(s)", nota)
        self.assertIn("(f0.pdf, f1.pdf, f2.pdf)", nota)
        self.assertNotIn("f3.pdf", nota)
        self.assertNotIn("f4.pdf", nota)

    def test_nome_em_falta_vazio_ou_nulo_usa_marcador(self) -> None:
        for a in ({"contentType": "application/pdf"},
                  {"name": "", "contentType": "application/pdf"},
                  {"name": None, "contentType": "application/pdf"}):
            with self.subTest(anexo=a):
                self.assertIn("((sem nome))",
                              anexos.nota_anexos_ignorados([a]))

    def test_nomes_misturados_com_marcador(self) -> None:
        nota = anexos.nota_anexos_ignorados(
            [{"name": "a.pdf", "contentType": "application/pdf"},
             {"contentType": "application/zip"}])
        self.assertIn("(a.pdf, (sem nome))", nota)
        self.assertIn("anexou 2 outro(s)", nota)

    def test_content_type_em_falta_ou_nulo_conta_como_outro(self) -> None:
        for a in ({"name": "x"}, {"name": "x", "contentType": None}):
            with self.subTest(anexo=a):
                nota = anexos.nota_anexos_ignorados([a])
                self.assertIn("anexou 1 outro(s)", nota)
                self.assertNotIn("vídeo", nota)

    def test_video_e_reconhecido_so_em_minusculas(self) -> None:
        nota = anexos.nota_anexos_ignorados(
            [{"name": "v.mp4", "contentType": "VIDEO/MP4"}])
        self.assertIn("anexou 1 outro(s)", nota)
        self.assertNotIn("O cliente anexou vídeo", nota)

    def test_imagem_ignorada_por_tamanho_conta_como_outro(self) -> None:
        nota = anexos.nota_anexos_ignorados(
            [{"name": "grande.jpg", "contentType": "image/jpeg",
              "size": 10 * 1024 * 1024}])
        self.assertIn("anexou 1 outro(s)", nota)
        self.assertIn("(grande.jpg)", nota)

    def test_nao_altera_a_lista_de_entrada(self) -> None:
        entrada = [{"name": "a.pdf", "contentType": "application/pdf"},
                   {"name": "v.mp4", "contentType": "video/mp4"}]
        copia = [dict(a) for a in entrada]
        anexos.nota_anexos_ignorados(entrada)
        self.assertEqual(entrada, copia)


class IntegracaoTests(unittest.TestCase):
    def test_ignorados_da_selecao_alimentam_a_nota(self) -> None:
        foto = _anexo("foto.jpg")
        pdf = _anexo("fatura.pdf", "application/pdf")
        video = _anexo("v.mp4", "video/mp4")
        imagens, ignorados = anexos.selecionar_anexos_de_imagem(
            [foto, pdf, video])
        self.assertEqual(imagens, [foto])
        nota = anexos.nota_anexos_ignorados(ignorados)
        self.assertIn("O cliente anexou vídeo", nota)
        self.assertIn("(fatura.pdf)", nota)

    def test_sem_ignorados_nao_ha_nota(self) -> None:
        _, ignorados = anexos.selecionar_anexos_de_imagem([_anexo()])
        self.assertEqual(anexos.nota_anexos_ignorados(ignorados), "")


if __name__ == "__main__":
    unittest.main()
