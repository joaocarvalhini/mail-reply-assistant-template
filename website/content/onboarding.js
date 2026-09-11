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
  // Último passo: o formulário valida e termina aqui. Nada é enviado nem
  // guardado — não há backend nesta fase — por isso o destino das respostas é
  // um ficheiro JSON descarregado pelo próprio, que a equipa importa com
  // `python criar_loja.py --importar` para preparar a automação da loja.
  fim: {
    titulo: 'Obrigado.',
    nota: 'A informação desta página não foi enviada nem guardada. Descarregue as respostas em JSON: a equipa usa esse ficheiro para preparar a automação da sua loja.',
    download: 'Descarregar respostas (JSON)',
  },
};
