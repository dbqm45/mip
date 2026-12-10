import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';

export function AccountList() {
  const [accounts, setAccounts] = useState<{ accountId: number; name: string }[]>([]);
  useEffect(() => {
    fetch('/api/v2/accounts').then((r) => r.json()).then(setAccounts);
  }, []);
  return (
    <ul>
      {accounts.map((a) => (
        <li key={a.accountId}>
          <Link to={`/accounts/${a.accountId}`}>{a.name}</Link>
        </li>
      ))}
    </ul>
  );
}
