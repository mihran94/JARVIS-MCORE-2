import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CodingBundleReport } from '../components/CodingBundleReport';
import type { SelfDevBundle } from '../types';

const bundle: SelfDevBundle = {
  bundle_id: 'fixture', gap_id: 'safe-docs', provider_id: 'codex', status: 'prepared',
  summary: 'Documented the local workflow.', workspace: 'local', branch: 'review/docs',
  base_commit: 'abc', changed_files: ['docs/workflow.md'], diff: '+Local review instructions',
  test_command: 'pytest', test_results: [{ exit_code: 0, isolation_ok: true, duration_seconds: 1 }],
  secret_scan: { clean: true }, rollback_plan: 'Discard the isolated branch.',
  errors: [], requires_owner_review: true, activated: false, merged: false,
};

describe('Coding Agent progress', () => {
  it('does not present a plan, test or file as completed while the backend is preparing', () => {
    render(<CodingBundleReport running request="Document local workflow" bundle={null} />);
    expect(screen.getByRole('status')).toHaveTextContent('Preparing a change bundle');
    expect(screen.queryByText(/passed/)).not.toBeInTheDocument();
    expect(screen.queryByText('Changed files')).not.toBeInTheDocument();
  });

  it('shows only evidence actually returned in the bundle', () => {
    render(<CodingBundleReport running={false} request="Document local workflow" bundle={bundle} />);
    expect(screen.getByRole('status')).toHaveTextContent('Prepared for owner review');
    expect(screen.getByText('docs/workflow.md')).toBeInTheDocument();
    expect(screen.getByText('Recorded checks passed in isolation.')).toBeInTheDocument();
    expect(screen.getByText('Review proposed diff')).toBeInTheDocument();
  });

  it('does not display a diff after a finding or declare unrun checks passed', () => {
    render(<CodingBundleReport running={false} request={null}
      bundle={{ ...bundle, secret_scan: { clean: false }, test_results: [] }} />);
    expect(screen.queryByText(/Local review instructions/)).not.toBeInTheDocument();
    expect(screen.getByText('No test run recorded.')).toBeInTheDocument();
  });
});
