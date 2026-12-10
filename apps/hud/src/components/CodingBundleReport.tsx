import type { SelfDevBundle } from '../types';

interface CodingBundleReportProps {
  running: boolean;
  request: string | null;
  bundle: SelfDevBundle | null;
}

export function CodingBundleReport({ running, request, bundle }: CodingBundleReportProps) {
  const cleanPreview = bundle?.status === 'prepared' && bundle.secret_scan?.clean === true && bundle.diff;
  const verification = bundle?.test_results ?? [];
  const validTests = verification.length > 0 && verification.every(result => result.exit_code === 0 && result.isolation_ok);

  return (
    <section className="coding-bundle-report panel" aria-labelledby="coding-report-title">
      <h3 id="coding-report-title">Coding Agent progress</h3>
      <p role="status">{running ? 'Preparing a change bundle…' : bundle
        ? bundle.status === 'prepared' ? 'Prepared for owner review' : 'Bundle status: ' + bundle.status
        : 'No coding job started'}</p>
      {request && <p><strong>Request:</strong> {request}</p>}
      {bundle && !running && <>
        <p><strong>Result:</strong> {bundle.summary}</p>
        <dl className="kv">
          <div><dt>Provider</dt><dd>{bundle.provider_id}</dd></div>
          <div><dt>Branch</dt><dd>{bundle.branch || 'None'}</dd></div>
          <div><dt>Owner review</dt><dd>{bundle.requires_owner_review ? 'Required' : 'Not required'}</dd></div>
          <div><dt>Activated</dt><dd>{bundle.activated ? 'Yes' : 'No'}</dd></div>
          <div><dt>Merged</dt><dd>{bundle.merged ? 'Yes' : 'No'}</dd></div>
        </dl>
        <h4>Changed files</h4>
        {bundle.changed_files.length ? <ul className="list">
          {bundle.changed_files.map(path => <li key={path}><code>{path}</code></li>)}
        </ul> : <p>No changed files reported.</p>}
        <h4>Verification</h4>
        <p>{!bundle.secret_scan ? 'Secret scan not reported.' :
          bundle.secret_scan.clean ? 'Secret scan clean.' : 'Secret scan found issues. Change preview is hidden.'}</p>
        <p>{verification.length ? validTests ? 'Recorded checks passed in isolation.' : 'One or more recorded checks failed or lacked isolation.'
          : 'No test run recorded.'}</p>
        {verification.length > 0 && <ul className="list">{verification.map((result, index) => (
          <li key={index}>Check {index + 1}: exit {result.exit_code}; {result.isolation_ok ? 'isolated' : 'isolation not verified'}</li>
        ))}</ul>}
        {cleanPreview && <details>
          <summary>Review proposed diff</summary>
          <pre className="coding-bundle-diff" tabIndex={0}>{bundle.diff}</pre>
        </details>}
        {bundle.rollback_plan && <details><summary>Rollback plan</summary><p>{bundle.rollback_plan}</p></details>}
        {!!bundle.errors.length && <ul className="evidence">
          {bundle.errors.map((error, index) => <li key={index} data-r="fail">{error}</li>)}
        </ul>}
      </>}
    </section>
  );
}
