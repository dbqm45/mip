const express = require('express');
const router = express.Router();
const { authorize } = require('./auth');

router.get('/orders', listOrders);
router.get('/orders/:id', getOrder);
router.post('/orders', authorize('order:create'), createOrder);
router.post('/orders/:id/cancel', authorize('order:cancel'), cancelOrder);

module.exports = router;
