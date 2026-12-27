import React, { useMemo } from 'react';
import katex from 'katex';
import 'katex/dist/katex.min.css';

interface MathTextProps {
  text: string;
  className?: string;
}

interface Segment {
  type: 'text' | 'inline_math' | 'display_math';
  value: string;
}

const MATH_SPLIT_RE = /(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)/g;

function splitMathSegments(input: string): Segment[] {
  if (!input || !input.includes('$')) {
    return [{ type: 'text', value: input || '' }];
  }
  const parts = input.split(MATH_SPLIT_RE);
  const segs: Segment[] = [];
  for (const part of parts) {
    if (!part) continue;
    if (part.startsWith('$$') && part.endsWith('$$') && part.length > 4) {
      segs.push({ type: 'display_math', value: part.slice(2, -2).trim() });
    } else if (part.startsWith('$') && part.endsWith('$') && part.length > 2) {
      segs.push({ type: 'inline_math', value: part.slice(1, -1).trim() });
    } else {
      segs.push({ type: 'text', value: part });
    }
  }
  return segs;
}

export const MathText: React.FC<MathTextProps> = ({ text, className = '' }) => {
  const segments = useMemo(() => splitMathSegments(text), [text]);

  return (
    <span className={className}>
      {segments.map((seg, idx) => {
        if (seg.type === 'text') {
          return <React.Fragment key={idx}>{seg.value}</React.Fragment>;
        }
        try {
          const html = katex.renderToString(seg.value, {
            displayMode: seg.type === 'display_math',
            throwOnError: false,
            strict: 'ignore',
          });
          return (
            <span
              key={idx}
              className={seg.type === 'display_math' ? 'block my-2 overflow-x-auto' : 'inline-block align-baseline'}
              dangerouslySetInnerHTML={{ __html: html }}
            />
          );
        } catch {
          return (
            <code key={idx} className="font-mono text-[13px] px-1 rounded bg-[#EEF1E8]">
              {seg.value}
            </code>
          );
        }
      })}
    </span>
  );
};
