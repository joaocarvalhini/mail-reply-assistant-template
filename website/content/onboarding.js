// Contrato do onboarding pós-venda. Os dados estruturais — blocos, campos,
// escolhas, condições — vivem em content/onboarding.json, a fonte canónica
// neutra, partilhada pelos dois consumidores: o website (o import abaixo) e o
// importador Python (admissao/onboarding.py), que recusa qualquer campo onb.*
// que não conheça. Não há terceiro contrato: mudou o JSON, mudaram os dois.
import contract from './onboarding.json' with { type: 'json' };

export const onboardingContract = contract;

// Copy do fluxo. Os textos dos campos vivem no contrato; aqui fica o resto —
// e o resto é só do site: o Python não precisa de rótulos de navegação.
export const onboardingConfig = {
  eyebrow: 'ONBOARDING',
  title: 'Vamos preparar o assistente.',
  intro: 'Vamos começar pelo essencial. Parte desta informação poderá já estar preenchida com os dados que nos forneceu anteriormente.',
  voltar: 'Voltar',
  seguinte: 'Seguinte',
  progresso: (atual, total) => `Passo ${atual} de ${total}`,
  // Último passo: o formulário valida e termina aqui. O CTA principal envia
  // as respostas para POST /api/onboarding, que as valida contra o contrato e
  // guarda no D1; a confirmação só aparece depois dessa resposta real. O
  // download do JSON continua disponível como cópia de segurança — o ficheiro
  // é o mesmo formato que a equipa importa com `python criar_loja.py
  // --importar` para preparar a automação da loja.
  fim: {
    titulo: 'Obrigado.',
    nota: 'Envie as respostas à equipa. Pode também descarregar uma cópia em JSON — é esse ficheiro que a equipa usa para preparar a automação da sua loja.',
    enviar: 'Enviar respostas',
    enviando: 'A enviar as respostas…',
    enviado: 'Respostas recebidas. A equipa dá seguimento por email.',
    erro: 'Não foi possível enviar. As respostas continuam nesta página — tente novamente, ou descarregue o JSON e envie-o à equipa.',
    erroValidacao: 'Corrija os campos assinalados antes de enviar.',
    download: 'Descarregar respostas (JSON)',
  },
};
