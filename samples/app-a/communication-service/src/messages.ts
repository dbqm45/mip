import { Router } from 'express';
import { requireRole } from './security';

export const messages = Router();

messages.get('/messages', listMessages);
messages.post('/messages/send', requireRole('ops'), sendMessage);
messages.get('/messages/templates', listTemplates);
