import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '../context/AuthContext';
import { ToastProvider } from '../context/ToastContext';
import LoginPage from '../pages/auth/LoginPage';
import { formatINR } from '../utils/format';

describe('Rajevo PeopleHub Frontend', () => {
  it('formats INR currency properly', () => {
    expect(formatINR(120000)).toContain('1,20,000');
    expect(formatINR(0)).toContain('0');
  });

  it('renders shared login page without role selector or signup', () => {
    render(
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AuthProvider>
          <ToastProvider>
            <LoginPage />
          </ToastProvider>
        </AuthProvider>
      </MemoryRouter>
    );
    expect(screen.getAllByText(/Rajevo PeopleHub/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Welcome to Rajevo Private Limited/i)).toBeInTheDocument();
    expect(screen.getByText(/Sign in to Rajevo PeopleHub and access your workplace\./i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText('name@company.com')).toBeInTheDocument();
    expect(screen.getByText(/Forgot Password\?/i)).toBeInTheDocument();
    expect(screen.queryByText(/Create account|Sign up/i)).not.toBeInTheDocument();
  });
});
