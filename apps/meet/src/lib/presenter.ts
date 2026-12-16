/** The presenter's name for this meeting (chosen by the company in the admin panel). */
import { createContext, useContext } from 'react';

import { PRESENTER_NAME } from '@/lib/config';

export const PresenterContext = createContext<string>(PRESENTER_NAME);
export const usePresenterName = (): string => useContext(PresenterContext);
