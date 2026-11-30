import { Router } from 'express';
import { requireRole } from './security';

export const orders = Router();

orders.get('/orders', listOrders);
orders.get('/orders/:id', getOrder);
orders.post('/orders', requireRole('order:create'), createOrder);
