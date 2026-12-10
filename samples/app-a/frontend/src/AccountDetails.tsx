import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

export function AccountDetails() {
  const { accountId } = useParams();
  const [account, setAccount] = useState<{ name: string } | null>(null);
  useEffect(() => {
    fetch(`/api/v2/accounts/${accountId}`).then((r) => r.json()).then(setAccount);
  }, [accountId]);
  return (
    <section>
      <h1>{account?.name}</h1>
      <Link to={`/accounts/${accountId}/edit`}>Edit</Link>
      <Link to="/accounts">Back to the list</Link>
    </section>
  );
}
