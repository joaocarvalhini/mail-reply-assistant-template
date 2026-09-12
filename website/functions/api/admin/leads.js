// GET /api/admin/leads — lista resumida dos leads, mais recentes primeiro.
import { consulta, resumirLead } from '../../_lib/admin.js';

const handler = consulta('leads', resumirLead);

export const onRequestGet = handler.listar;
export const onRequest = handler.outroMetodo;
