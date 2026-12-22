import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';

import { Layout } from '@/components/Layout';
import { ApiError } from '@/lib/api';
import { Documents } from '@/pages/Documents';
import { AcceptInvite, Login } from '@/pages/Login';
import { Meetings } from '@/pages/Meetings';
import { Live } from '@/pages/Live';
import { Insights } from '@/pages/Insights';
import { Suggestions } from '@/pages/Suggestions';
import { Pages } from '@/pages/Pages';
import { PresenterPage } from '@/pages/Presenter';
import { Products } from '@/pages/Products';
import { Share } from '@/pages/Share';
import { Teach } from '@/pages/Teach';
import { Team } from '@/pages/Team';
import { TestPage } from '@/pages/Test';
import { Plans } from '@/pages/Plans';
import { Booking } from '@/pages/Booking';
import { Workflows } from '@/pages/Workflows';

/** A sign-in that ran out sends the person to the login page. */
function onError(error: unknown): void {
  const open = ['/login', '/accept-invite'].includes(location.pathname);
  if (error instanceof ApiError && error.status === 401 && !open) location.assign('/login');
}

export function App() {
  const [client] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError }),
        mutationCache: new MutationCache({ onError }),
        defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/accept-invite" element={<AcceptInvite />} />
          <Route element={<Layout />}>
            <Route path="/products" element={<Products />} />
            <Route path="/team" element={<Team />} />
            <Route path="/p/:productId/presenter" element={<PresenterPage />} />
            <Route path="/p/:productId/documents" element={<Documents />} />
            <Route path="/p/:productId/pages" element={<Pages />} />
            <Route path="/p/:productId/workflows" element={<Workflows />} />
            <Route path="/p/:productId/plans" element={<Plans />} />
            <Route path="/p/:productId/booking" element={<Booking />} />
            <Route path="/p/:productId/teach" element={<Teach />} />
            <Route path="/p/:productId/test" element={<TestPage />} />
            <Route path="/p/:productId/share" element={<Share />} />
            <Route path="/p/:productId/meetings" element={<Meetings />} />
            <Route path="/p/:productId/live" element={<Live />} />
            <Route path="/p/:productId/suggestions" element={<Suggestions />} />
            <Route path="/p/:productId/insights" element={<Insights />} />
          </Route>
          <Route path="*" element={<Navigate to="/products" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
