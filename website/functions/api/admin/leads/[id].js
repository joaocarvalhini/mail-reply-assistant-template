// GET /api/admin/leads/:id — um lead, com o payload completo.
import { consulta, resumirLead } from '../../../_lib/admin.js';

const handler = consulta('leads', resumirLead);

export const onRequestGet = handler.obter;
export const onRequest = handler.outroMetodo;
