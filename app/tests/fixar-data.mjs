// Prova executável de que a suite NÃO depende da data do sistema (B1): fixa o
// relógio de TODO o processo — incluindo os child processes do node --test —
// num instante longe do presente e corre a suite assim:
//
//   cd app && npm run test:calendario
//   DATA_FIXA=2019-01-01T00:00:00.000Z npm run test:calendario
//
// Se algum teste falhar com a data fixa mas passar com a real (ou vice-versa),
// esse teste consulta o relógio do sistema em vez do relógio injetado
// (criarWorker({ relogio })) — é uma regressão, não um flake.
const FIXO = new Date(process.env.DATA_FIXA ?? '2035-03-01T12:00:00.000Z').getTime();
const DataReal = Date;

class DataFixa extends DataReal {
  constructor(...args) {
    if (args.length === 0) super(FIXO);
    else super(...args);
  }

  static now() { return FIXO; }
}

globalThis.Date = DataFixa;
