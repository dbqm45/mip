import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

export function CustomerHistory() {
  const { id } = useParams();
  const [changes, setChanges] = useState([]);
  useEffect(() => {
    fetch(`/api/customers/${id}/history`).then((r) => r.json()).then(setChanges);
  }, [id]);
  return (
    <section>
      <ul>{changes.map((c) => <li key={c.at}>{c.what}</li>)}</ul>
      <Link to={`/customers/${id}`}>Back to the customer</Link>
    </section>
  );
}
