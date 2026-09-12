// GET /api/admin/onboardings/:id — um onboarding, com o payload completo.
import { consulta, resumirOnboarding } from '../../../_lib/admin.js';

const handler = consulta('onboardings', resumirOnboarding);

export const onRequestGet = handler.obter;
export const onRequest = handler.outroMetodo;
