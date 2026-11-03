/**
 * Main dashboard screen displaying the authenticated user's profile, standing, and metrics.
 */

import { useState } from 'react';
import {
  ActivityIndicator,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';

import { useAuth } from '../../auth/AuthContext';
import type { AccountStatus, VerificationStatus } from '../../types/auth';

/**
 * Determine badge styling and human-readable label for an account sanction status.
 *
 * @param status - The account status value.
 * @returns Visual theme colors and display text.
 */
function getAccountStatusBadge(status: AccountStatus) {
  switch (status) {
    case 'active':
      return { label: 'Active', bg: '#e8f5e9', text: '#1b5e20' };
    case 'suspended':
      return { label: 'Suspended', bg: '#fff8e1', text: '#b78103' };
    case 'banned':
      return { label: 'Banned', bg: '#ffebee', text: '#c62828' };
    default:
      return { label: status, bg: '#f5f5f5', text: '#616161' };
  }
}

/**
 * Determine badge styling and human-readable label for an identity verification state.
 *
 * @param status - The verification status value.
 * @returns Visual theme colors and display text.
 */
function getVerificationStatusBadge(status: VerificationStatus) {
  switch (status) {
    case 'verified':
      return { label: 'Verified', bg: '#e8f5e9', text: '#1b5e20' };
    case 'pending':
      return { label: 'Pending Review', bg: '#e3f2fd', text: '#0d47a1' };
    case 'rejected':
      return { label: 'Rejected', bg: '#ffebee', text: '#c62828' };
    case 'unverified':
      return { label: 'Unverified', bg: '#f5f5f5', text: '#757575' };
    default:
      return { label: status, bg: '#f5f5f5', text: '#616161' };
  }
}

/**
 * Screen presenting user profile details, reputation scores, and session termination control.
 *
 * @returns The rendered home screen component.
 */
export function HomeScreen() {
  const { user, logout, refreshUser } = useAuth();
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const onRefresh = async () => {
    setIsRefreshing(true);
    try {
      await refreshUser();
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleLogout = async () => {
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      setIsLoggingOut(false);
    }
  };

  if (!user) {
    return null;
  }

  const accountBadge = getAccountStatusBadge(user.account_status);
  const verificationBadge = getVerificationStatusBadge(user.verification_status);

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        refreshControl={
          <RefreshControl
            refreshing={isRefreshing}
            onRefresh={onRefresh}
            colors={['#287a45']}
            tintColor="#287a45"
          />
        }
      >
        <View style={styles.header}>
          <Text style={styles.brand}>Questly</Text>
          <Text style={styles.greeting}>Welcome, {user.full_name}</Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Account Profile</Text>

          <View style={styles.row}>
            <Text style={styles.label}>Full Name</Text>
            <Text style={styles.value}>{user.full_name}</Text>
          </View>

          <View style={styles.divider} />

          <View style={styles.row}>
            <Text style={styles.label}>Email</Text>
            <Text style={styles.value}>{user.email}</Text>
          </View>

          <View style={styles.divider} />

          <View style={styles.row}>
            <Text style={styles.label}>Phone</Text>
            <Text style={styles.value}>{user.phone_number}</Text>
          </View>

          <View style={styles.divider} />

          <View style={styles.badgesRow}>
            <View style={[styles.badge, { backgroundColor: accountBadge.bg }]}>
              <Text style={[styles.badgeText, { color: accountBadge.text }]}>
                {accountBadge.label}
              </Text>
            </View>

            <View style={[styles.badge, { backgroundColor: verificationBadge.bg }]}>
              <Text style={[styles.badgeText, { color: verificationBadge.text }]}>
                {verificationBadge.label}
              </Text>
            </View>
          </View>
        </View>

        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Adventurer Stats</Text>

          <View style={styles.statsGrid}>
            <View style={styles.statBox}>
              <Text style={styles.statLabel}>Level</Text>
              <Text style={styles.statValue}>{user.level}</Text>
            </View>

            <View style={styles.statBox}>
              <Text style={styles.statLabel}>XP</Text>
              <Text style={styles.statValue}>{user.xp}</Text>
            </View>

            <View style={styles.statBox}>
              <Text style={styles.statLabel}>Trust Score</Text>
              <Text style={styles.statValue}>{user.trust_score}</Text>
            </View>
          </View>

          {user.completion_rate !== undefined ? (
            <View style={styles.statFooterRow}>
              <Text style={styles.statFooterLabel}>Quest Completion Rate</Text>
              <Text style={styles.statFooterValue}>{user.completion_rate}%</Text>
            </View>
          ) : null}
        </View>

        <TouchableOpacity
          style={[styles.logoutButton, isLoggingOut && styles.disabledButton]}
          onPress={handleLogout}
          disabled={isLoggingOut}
          activeOpacity={0.8}
        >
          {isLoggingOut ? (
            <ActivityIndicator color="#b91c1c" />
          ) : (
            <Text style={styles.logoutButtonText}>Log Out</Text>
          )}
        </TouchableOpacity>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#f3f7f4',
  },
  scrollContent: {
    padding: 16,
    paddingBottom: 32,
  },
  header: {
    marginTop: 8,
    marginBottom: 20,
  },
  brand: {
    fontSize: 12,
    fontWeight: '700',
    color: '#287a45',
    letterSpacing: 1.5,
    textTransform: 'uppercase',
  },
  greeting: {
    fontSize: 24,
    fontWeight: '700',
    color: '#17231c',
    marginTop: 4,
  },
  card: {
    backgroundColor: '#ffffff',
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: '#d6e2d9',
    marginBottom: 16,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: '700',
    color: '#17231c',
    marginBottom: 16,
  },
  row: {
    paddingVertical: 8,
  },
  label: {
    fontSize: 12,
    color: '#6e7d73',
    marginBottom: 4,
  },
  value: {
    fontSize: 15,
    color: '#17231c',
    fontWeight: '500',
  },
  divider: {
    height: 1,
    backgroundColor: '#eef2ef',
  },
  badgesRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 16,
  },
  badge: {
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 8,
  },
  badgeText: {
    fontSize: 12,
    fontWeight: '600',
  },
  statsGrid: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: 12,
  },
  statBox: {
    flex: 1,
    backgroundColor: '#f7faf8',
    borderRadius: 12,
    padding: 14,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#e5ece7',
  },
  statLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: '#6e7d73',
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    marginBottom: 4,
  },
  statValue: {
    fontSize: 20,
    fontWeight: '700',
    color: '#287a45',
  },
  statFooterRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 14,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: '#eef2ef',
  },
  statFooterLabel: {
    fontSize: 13,
    color: '#55665b',
  },
  statFooterValue: {
    fontSize: 14,
    fontWeight: '600',
    color: '#17231c',
  },
  logoutButton: {
    backgroundColor: '#fee2e2',
    borderWidth: 1,
    borderColor: '#fca5a5',
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  disabledButton: {
    opacity: 0.6,
  },
  logoutButtonText: {
    color: '#b91c1c',
    fontSize: 15,
    fontWeight: '600',
  },
});
