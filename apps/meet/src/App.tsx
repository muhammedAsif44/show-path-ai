import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router';

import { TooltipProvider } from '@/components/ui/tooltip';
import { JoinPage } from '@/routes/JoinPage';
import { CheckPage } from '@/routes/CheckPage';
import { NotFoundPage } from '@/routes/NotFoundPage';
import { LeftPage } from '@/routes/LeftPage';
import { BookPage } from '@/routes/BookPage';

// The room pulls in LiveKit (a large library), so it is loaded only when someone enters a room.
const RoomPage = lazy(() => import('@/routes/RoomPage').then((m) => ({ default: m.RoomPage })));
// A team member joining a customer's meeting from the admin panel (also needs LiveKit).
const StaffPage = lazy(() => import('@/routes/StaffPage').then((m) => ({ default: m.StaffPage })));

// Only exists in development (npm run dev). It is left out of the production build.
const RoomPreview = import.meta.env.DEV ? lazy(() => import('@/dev/RoomPreview')) : null;
const VideoArrowPreview = import.meta.env.DEV
  ? lazy(() => import('@/dev/VideoArrowPreview'))
  : null;

export function App() {
  return (
    <TooltipProvider>
      <Routes>
        <Route path="/join/:code" element={<JoinPage />} />
        <Route path="/check" element={<CheckPage />} />
        <Route path="/book/:slug" element={<BookPage />} />
        <Route
          path="/m/:meetingId"
          element={
            <Suspense fallback={null}>
              <RoomPage />
            </Suspense>
          }
        />
        <Route
          path="/staff"
          element={
            <Suspense fallback={null}>
              <StaffPage />
            </Suspense>
          }
        />
        <Route path="/left" element={<LeftPage />} />
        {RoomPreview && (
          <Route
            path="/dev/room"
            element={
              <Suspense fallback={null}>
                <RoomPreview />
              </Suspense>
            }
          />
        )}
        {VideoArrowPreview && (
          <Route
            path="/dev/video-arrow"
            element={
              <Suspense fallback={null}>
                <VideoArrowPreview />
              </Suspense>
            }
          />
        )}
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </TooltipProvider>
  );
}
