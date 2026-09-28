---
title: Documentação
type: index
status: implemented
tags:
  - moc
  - template
---

# Documentação

Áreas com estatutos diferentes: documentação atual, decisões, memória de
desenvolvimento e histórico de uma instalação.

| Área | O que é | Usar para |
|---|---|---|
| [`template/`](template/README.md) | A documentação do produto | Perceber a arquitetura, criar uma loja nova, trocar de fornecedor de correio ou de plataforma de comércio |
| [`project-memory/`](project-memory/README.md) | Memória do desenvolvimento | Recuperar contexto seletivamente; política comum em [`AGENTS.md`](../AGENTS.md) |
| [`decisoes/`](decisoes/) | As decisões que não se leem no código | Perceber porque é que uma coisa está como está, e quando a rever |
| [`case-study/tripat3s/`](case-study/tripat3s/README.md) | A auditoria da primeira instalação, congelada | Perceber *porquê* — custos medidos, métricas reais, decisões e o que se perdeu com cada uma |

## Comece aqui

| Quero… | Ler |
|---|---|
| perceber como isto está organizado | [`template/README.md`](template/README.md) |
| admitir um cliente novo | [`template/admissao-de-uma-loja.md`](template/admissao-de-uma-loja.md) |
| pôr o assistente numa loja nova | [`template/como-acrescentar-uma-loja.md`](template/como-acrescentar-uma-loja.md) |
| preparar um host novo de provisionamento (ensaio M2-D) | [`template/como-preparar-um-host.md`](template/como-preparar-um-host.md) |
| saber porque é que umas lojas partilham servidor e outras não | [`decisoes/2026-09-10-alojamento-hibrido.md`](decisoes/2026-09-10-alojamento-hibrido.md) |
| preparar a chamada com um lojista novo | [`template/guiao-de-onboarding.md`](template/guiao-de-onboarding.md) |
| usar Gmail ou IMAP em vez do Outlook | [`template/como-acrescentar-um-fornecedor.md`](template/como-acrescentar-um-fornecedor.md) |
| usar WooCommerce em vez da Shopify | [`template/como-acrescentar-uma-plataforma-de-comercio.md`](template/como-acrescentar-uma-plataforma-de-comercio.md) |
| consultar custos medidos na primeira instalação, à data da auditoria | [`case-study/tripat3s/06-engineering/cost-optimization.md`](case-study/tripat3s/06-engineering/cost-optimization.md) |
| verificar limitações atuais do assistente | [Âmbito do manual](../README.md#âmbito--o-que-este-assistente-não-faz), confrontado com código, configuração e testes atuais |
| trabalhar no website e no intake | [`website/README.md`](../website/README.md), implementação e testes respetivos |

## Sobre o case study

Os 32 documentos em `case-study/tripat3s/` descrevem a primeira loja a correr
este sistema em produção, tal como era no commit auditado. Ficam por uma razão:
os números que contêm — custo por email, precisão de escalação, o que a janela
de 60 dias da Shopify custa na prática — foram medidos numa caixa real e num
negócio real. Um documento genérico não os poderia afirmar.

Não são a documentação do template, e não devem ser seguidos para instalar uma
loja. Os caminhos e nomes de ficheiro que citam são os dessa instalação, antes
de o template ter sido separado dela.

Se quiser um case study da sua própria loja, escreva-o numa pasta irmã
(`case-study/<a-sua-loja>/`) em vez de editar este.
