import { useQuery } from '@tanstack/react-query'
import { api } from '../services/api'
import { useSession } from '../app/session'
export function useResource<T>(path: string | undefined) {
  const { user } = useSession()
  return useQuery({ queryKey: ['erp', user?.account_id, path], enabled: Boolean(user && path),
    queryFn: ({ signal }) => api<T>(path!, { signal }),
  })
}
