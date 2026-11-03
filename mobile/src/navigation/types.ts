/**
 * Navigation route parameter specifications and navigation property typings.
 */

import type { NativeStackNavigationProp } from '@react-navigation/native-stack';

/**
 * Route parameter map for the root application navigator.
 */
export type RootStackParamList = {
  Login: undefined;
  Register: undefined;
  Home: undefined;
};

/**
 * Navigation property type for the login screen.
 */
export type LoginScreenNavigationProp = NativeStackNavigationProp<RootStackParamList, 'Login'>;

/**
 * Navigation property type for the registration screen.
 */
export type RegisterScreenNavigationProp = NativeStackNavigationProp<
  RootStackParamList,
  'Register'
>;

/**
 * Navigation property type for the home dashboard screen.
 */
export type HomeScreenNavigationProp = NativeStackNavigationProp<RootStackParamList, 'Home'>;
