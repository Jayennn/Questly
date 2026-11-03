/**
 * Authentication context provider and consumption hook for managing user sessions.
 */

import React, { createContext, useContext, useEffect, useState, useMemo } from 'react';

import * as apiClient from '../api/client';
import type {
  LoginCredentials,
  RegisterPayload,
  User,
} from '../types/auth';
import { clearTokens, getAccessToken, getRefreshToken, saveTokens } from './tokenStorage';

/**
 * Shape of the context value exposed to the component tree.
 */
export interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: (options?: { all_devices?: boolean }) => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

/**
 * Component providing session state and authentication actions to child components.
 *
 * @param props - React children to receive authentication context.
 * @returns The wrapped provider component.
 */
export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    let isMounted = true;

    async function bootstrapSession() {
      try {
        const [accessToken, refreshToken] = await Promise.all([
          getAccessToken(),
          getRefreshToken(),
        ]);

        if (!accessToken && !refreshToken) {
          if (isMounted) {
            setUser(null);
            setIsLoading(false);
          }
          return;
        }

        const profile = await apiClient.fetchMe();
        if (isMounted) {
          setUser(profile);
        }
      } catch {
        await clearTokens();
        if (isMounted) {
          setUser(null);
        }
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    }

    bootstrapSession();

    return () => {
      isMounted = false;
    };
  }, []);

  const login = async (credentials: LoginCredentials): Promise<void> => {
    const response = await apiClient.login(credentials);
    await saveTokens({
      accessToken: response.access_token,
      refreshToken: response.refresh_token,
    });
    setUser(response.user);
  };

  const register = async (payload: RegisterPayload): Promise<void> => {
    const response = await apiClient.register(payload);
    await saveTokens({
      accessToken: response.access_token,
      refreshToken: response.refresh_token,
    });
    setUser(response.user);
  };

  const logout = async (options?: { all_devices?: boolean }): Promise<void> => {
    try {
      await apiClient.logout(options);
    } catch {
      // Local session termination must proceed even if the network call fails.
    } finally {
      await clearTokens();
      setUser(null);
    }
  };

  const refreshUser = async (): Promise<void> => {
    const profile = await apiClient.fetchMe();
    setUser(profile);
  };

  const value = useMemo<AuthContextType>(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      isLoading,
      login,
      register,
      logout,
      refreshUser,
    }),
    [user, isLoading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/**
 * Access the active authentication state and session operations.
 *
 * @returns The authentication context value.
 * @throws Error if invoked outside an AuthProvider hierarchy.
 */
export function useAuth(): AuthContextType {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
