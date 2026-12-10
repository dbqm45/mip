import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

export function CustomerList() {
  const [customers, setCustomers] = useState([]);
  useEffect(() => {
    fetch('/api/customers').then((r) => r.json()).then(setCustomers);
  }, []);
  const exportAll = () => fetch('/api/customers/export', { method: 'POST' });
  return (
    <section>
      <button onClick={exportAll}>Export</button>
      <ul>
        {customers.map((c) => (
          <li key={c.id}>
            <Link to={`/customers/${c.id}`}>{c.name}</Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
