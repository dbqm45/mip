import type { RouteObject } from 'react-router-dom';

export const routes: RouteObject[] = [
  { path: '/accounts', element: <AccountList /> },
  { path: '/accounts/:accountId', element: <AccountDetails /> },
  { path: '/accounts/:accountId/edit', element: <AccountEdit /> },
  { path: '/orders', element: <OrderList /> },
  { path: '/orders/:orderId', element: <OrderDetails /> },
  { path: '/messages', element: <MessageList /> },
];
