import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import App from '../App';

vi.mock('../services/api', () => ({
  default: {
    get: vi.fn().mockRejectedValue({ response: { status: 401 } }),
    post: vi.fn().mockRejectedValue({ response: { data: { detail: 'Invalid email or password.' } } }),
    interceptors: {
      request: { use: vi.fn() },
      response: { use: vi.fn() },
    },
  },
  extractErrorMessage: (err, fallback) => err?.response?.data?.detail || fallback,
  API_BASE_URL: 'http://localhost:8000',
}));

describe('KNOVI-AI Frontend', () => {
  it('renders login screen when unauthenticated', async () => {
    render(<App />);
    expect(await screen.findByText(/Welcome back/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/you@university.edu/i)).toBeInTheDocument();
  });

  it('toggles between Sign In and Register modes', async () => {
    render(<App />);
    const registerTab = await screen.findByRole('button', { name: /^Register$/i });
    fireEvent.click(registerTab);
    expect(screen.getByText(/Create your workspace/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Ananya Rao/i)).toBeInTheDocument();
  });
});
