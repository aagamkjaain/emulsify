import React from 'react';
import '@testing-library/jest-dom';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import axios from 'axios';
import App from './App';

jest.mock('axios');

describe('Emulsify App', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    axios.get.mockImplementation((url) => {
      if (url.endsWith('/documents')) {
        return Promise.resolve({
          data: {
            documents: ['policy.pdf'],
            document_details: [{ filename: 'policy.pdf', chunks_created: 12 }],
            total_count: 1,
          },
        });
      }
      return Promise.resolve({
        data: {
          message: 'PDF Policy Query System',
          status: 'running',
          weaviate: 'connected',
          gemini: 'configured',
        },
      });
    });
  });

  test('loads indexed documents from backend on mount', async () => {
    render(<App />);

    expect(await screen.findByText('policy.pdf')).toBeInTheDocument();
    expect(screen.getByText('12 chunks')).toBeInTheDocument();
  });

  test('displays live system status on Dashboard', async () => {
    render(<App />);
    await screen.findByText('policy.pdf');

    fireEvent.click(screen.getByText('Dashboard'));

    expect(screen.getByText('Welcome to Emulsify')).toBeInTheDocument();
    expect(screen.getAllByText('connected').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('configured')).toBeInTheDocument();
  });

  test('submits a query and renders answer and sources', async () => {
    axios.post.mockResolvedValueOnce({
      data: {
        answer: 'Your deductible is $500.',
        explanation: 'You pay $500 before coverage begins.',
        sources: ['policy.pdf'],
        cross_document_analysis: null,
      },
    });

    render(<App />);
    await screen.findByText('policy.pdf');

    const input = screen.getByPlaceholderText(/Ask any question about your document/i);
    fireEvent.change(input, { target: { value: 'What is my deductible?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }));

    await waitFor(() => {
      expect(screen.getByText('Your deductible is $500.')).toBeInTheDocument();
    });
    expect(screen.getByText('You pay $500 before coverage begins.')).toBeInTheDocument();
  });
});
