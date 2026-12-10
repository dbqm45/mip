import axios from 'axios';
import { useNavigate, useParams } from 'react-router-dom';

export function AccountEdit() {
  const { accountId } = useParams();
  const navigate = useNavigate();
  const save = async (form: unknown) => {
    await axios.put(`/api/v2/accounts/${accountId}`, form);
    navigate(`/accounts/${accountId}`);
  };
  return <form onSubmit={() => save({})}>...</form>;
}
