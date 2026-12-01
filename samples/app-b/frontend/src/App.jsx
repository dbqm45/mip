import { Routes, Route } from 'react-router-dom';

export default function App() {
  return (
    <Routes>
      <Route path="/customers" element={<CustomerList />} />
      <Route path="/customers/:id" element={<CustomerDetails />} />
      <Route path="/customers/:id/edit" element={<CustomerEdit />} />
      <Route path="/customers/:id/history" element={<CustomerHistory />} />
      <Route path="/orders" element={<OrderList />} />
      <Route path="/orders/:id" element={<OrderDetails />} />
      <Route path="/reports" element={<Reports />} />
      <Route path="/notifications" element={<NotificationList />} />
      <Route path="/notifications/templates" element={<NotificationTemplates />} />
      <Route path="/invoices" element={<InvoiceList />} />
      <Route path="/invoices/:id" element={<InvoiceDetails />} />
    </Routes>
  );
}
