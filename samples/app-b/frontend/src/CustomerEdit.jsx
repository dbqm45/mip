import axios from 'axios';
import { useNavigate, useParams } from 'react-router-dom';

export function CustomerEdit() {
  const { id } = useParams();
  const navigate = useNavigate();
  const save = async (form) => {
    await axios.put(`/api/customers/${id}`, form);
    navigate(`/customers/${id}`);
  };
  return <form onSubmit={save}>...</form>;
}
