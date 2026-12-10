import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';

export function CustomerDetails() {
  const { id } = useParams();
  const [customer, setCustomer] = useState(null);
  useEffect(() => {
    fetch(`/api/customers/${id}`).then((r) => r.json()).then(setCustomer);
  }, [id]);
  return (
    <section>
      <h1>{customer?.name}</h1>
      <Link to={`/customers/${id}/edit`}>Edit</Link>
      <Link to={`/customers/${id}/history`}>Change history</Link>
      <Link to="/customers">Back to the list</Link>
    </section>
  );
}
