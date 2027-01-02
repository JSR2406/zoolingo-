import React from 'react';

// An original vector illustration, not a measured waveform or model output.
export default function FieldArt({ compact = false }) {
  return (
    <svg className={compact ? 'field-art field-art-compact' : 'field-art'} viewBox="0 0 440 285" fill="none" aria-hidden="true" focusable="false">
      <defs><pattern id="fieldGrid" width="23" height="23" patternUnits="userSpaceOnUse"><path d="M23 0H0v23" stroke="#7E8B8B" strokeOpacity=".14" strokeWidth="1"/></pattern></defs>
      <rect x="0" y="0" width="440" height="285" rx="22" fill="#29292D"/>
      <rect x="12" y="12" width="416" height="260" rx="16" fill="url(#fieldGrid)"/>
      <circle cx="222" cy="143" r="110" stroke="#E1B77F" strokeOpacity=".17"/>
      <circle cx="222" cy="143" r="85" stroke="#E1B77F" strokeOpacity=".27" strokeDasharray="2 7"/>
      <circle cx="222" cy="143" r="62" fill="#51423A" stroke="#E1B77F" strokeWidth="1.5"/>
      <path d="M181 146c-3-17-9-28-12-42 18 1 31 6 40 19 4-2 9-3 13-3s9 1 13 3c9-13 22-18 40-19-3 14-9 25-12 42 4 23-12 40-41 40s-45-17-41-40Z" stroke="#F7D8A8" strokeWidth="3.5" strokeLinejoin="round"/>
      <path d="M199 151h2m41 0h2m-25 12 3 3 3-3m-3 3v7m-10-1c4 6 8 7 10 1 2 6 6 5 10-1" stroke="#F7D8A8" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>
      <path className="field-signal" d="M32 144h18l8-13 8 25 8-44 8 66 9-38 8 10 11-6h35m154 0h14l8 15 8-32 8 49 10-66 9 38 8-9 8 5h36" stroke="#F2C487" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
      <g fill="#BFC1BC" fontFamily="ui-monospace, monospace" fontSize="10" letterSpacing="1.1"><text x="25" y="32">FIELD NOTES / 01</text><text x="25" y="255">ILLUSTRATIVE SIGNAL — NOT LIVE AUDIO</text></g>
      <circle cx="399" cy="27" r="4" fill="#F2C487"/>
    </svg>
  );
}
