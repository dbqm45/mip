const cron = require('node-cron');
// nightly cleanup of abandoned orders
cron.schedule('0 2 * * *', cleanupAbandonedOrders);
