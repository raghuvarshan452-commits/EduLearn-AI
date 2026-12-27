import React from 'react';

interface AcademicMarkdownProps {
  content: string;
  className?: string;
}

export const AcademicMarkdown: React.FC<AcademicMarkdownProps> = ({ content, className = '' }) => {
  if (!content) return null;

  // Clean raw markers and prefixes that shouldn't appear in final study notes
  const cleanContent = content
    .replace(/^--- (?:Page|Slide|Document:).*?---\s*$/gm, '')
    .replace(/^#\s+[^\n]+\n/g, '') // remove redundant top-level h1 if already in card header
    .replace(/^\*\*Unit\*\*:[^\n]+\n/gm, '') // remove redundant unit line if already in card header
    .trim();

  // Helper to parse inline styles (**bold**, *italic*, `code`)
  const renderInline = (text: string): React.ReactNode[] => {
    // Regex for bold (**text** or __text__), inline code (`code`), italic (*text* or _text_)
    const parts: React.ReactNode[] = [];
    let remaining = text;
    let keyIdx = 0;

    while (remaining.length > 0) {
      // Inline Code: `code`
      const codeMatch = remaining.match(/^`([^`]+)`/);
      if (codeMatch) {
        parts.push(
          <code
            key={`c-${keyIdx++}`}
            className="px-1.5 py-0.5 rounded bg-[#EEF1E8] text-[#4F5D3F] font-mono text-[12px] border border-[#D8DFCE]"
          >
            {codeMatch[1]}
          </code>
        );
        remaining = remaining.slice(codeMatch[0].length);
        continue;
      }

      // Bold: **text**
      const boldMatch = remaining.match(/^\*\*([^*]+)\*\*/);
      if (boldMatch) {
        parts.push(
          <strong key={`b-${keyIdx++}`} className="font-semibold text-[#252923]">
            {boldMatch[1]}
          </strong>
        );
        remaining = remaining.slice(boldMatch[0].length);
        continue;
      }

      // Italic: *text* (single asterisk)
      const italicMatch = remaining.match(/^\*([^*]+)\*/);
      if (italicMatch) {
        parts.push(
          <em key={`i-${keyIdx++}`} className="italic text-[#5A5E55]">
            {italicMatch[1]}
          </em>
        );
        remaining = remaining.slice(italicMatch[0].length);
        continue;
      }

      // Plain text chunk up to next special char
      const nextSpecial = remaining.search(/[`*]/);
      if (nextSpecial === -1) {
        parts.push(remaining);
        break;
      } else if (nextSpecial === 0) {
        // Escaped or orphan special char
        parts.push(remaining[0]);
        remaining = remaining.slice(1);
      } else {
        parts.push(remaining.slice(0, nextSpecial));
        remaining = remaining.slice(nextSpecial);
      }
    }

    return parts;
  };

  // Split into blocks: code blocks, tables, headings, lists, paragraphs
  const lines = cleanContent.split('\n');
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockIdx = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // 1. Code Block: ```lang
    if (trimmed.startsWith('```')) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      i++; // skip closing ```
      blocks.push(
        <div key={`block-${blockIdx++}`} className="my-3 rounded-xl overflow-hidden border border-slate-800 shadow-xs">
          <pre className="bg-slate-900 text-slate-100 p-3.5 text-xs font-mono overflow-x-auto leading-relaxed">
            <code>{codeLines.join('\n')}</code>
          </pre>
        </div>
      );
      continue;
    }

    // 2. Table: lines starting and ending with |
    if (trimmed.startsWith('|') && trimmed.endsWith('|') && lines[i + 1]?.trim().includes('|---')) {
      const headerRow = trimmed.split('|').map(c => c.trim()).filter((_, idx, arr) => idx > 0 && idx < arr.length - 1);
      i += 2; // skip header and separator row |---|---|
      const dataRows: string[][] = [];

      while (i < lines.length && lines[i].trim().startsWith('|') && lines[i].trim().endsWith('|')) {
        const row = lines[i].trim().split('|').map(c => c.trim()).filter((_, idx, arr) => idx > 0 && idx < arr.length - 1);
        dataRows.push(row);
        i++;
      }

      blocks.push(
        <div key={`block-${blockIdx++}`} className="my-4 overflow-x-auto rounded-xl border border-[#E6E5DF]">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-[#EEF1E8] border-b border-[#D8DFCE]">
                {headerRow.map((h, hIdx) => (
                  <th key={hIdx} className="p-3 font-heading font-semibold text-[#252923]">
                    {renderInline(h)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E6E5DF] bg-white">
              {dataRows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-[#FBFAF7] transition-colors">
                  {row.map((cell, cIdx) => (
                    <td key={cIdx} className="p-3 text-[#252923] font-normal leading-relaxed">
                      {renderInline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // 3. Headings: ##, ###, ####
    if (trimmed.startsWith('#### ')) {
      blocks.push(
        <h5 key={`block-${blockIdx++}`} className="text-xs font-heading font-semibold text-[#5A5E55] mt-4 mb-2">
          {renderInline(trimmed.replace(/^####\s+/, ''))}
        </h5>
      );
      i++;
      continue;
    }
    if (trimmed.startsWith('### ')) {
      blocks.push(
        <h4 key={`block-${blockIdx++}`} className="text-sm font-heading font-semibold text-[#4F5D3F] mt-4 mb-2 flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-[#7D8F68]" />
          {renderInline(trimmed.replace(/^###\s+/, ''))}
        </h4>
      );
      i++;
      continue;
    }
    if (trimmed.startsWith('## ')) {
      blocks.push(
        <h3 key={`block-${blockIdx++}`} className="text-base font-heading font-semibold text-[#252923] mt-5 mb-2.5 pb-1.5 border-b border-[#E6E5DF] flex items-center gap-2">
          {renderInline(trimmed.replace(/^##\s+/, ''))}
        </h3>
      );
      i++;
      continue;
    }

    // 4. Bullet list items: - or * or •
    if (/^[-*•]\s+/.test(trimmed)) {
      const listItems: string[] = [];
      while (i < lines.length && /^[-*•]\s+/.test(lines[i].trim())) {
        listItems.push(lines[i].trim().replace(/^[-*•]\s+/, ''));
        i++;
      }
      blocks.push(
        <ul key={`block-${blockIdx++}`} className="my-2.5 space-y-1.5 pl-4 list-disc list-outside text-[13px] sm:text-sm text-[#252923] leading-relaxed">
          {listItems.map((item, lIdx) => (
            <li key={lIdx} className="pl-1">
              {renderInline(item)}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // 5. Numbered list items: 1. , 2. 
    if (/^\d+\.\s+/.test(trimmed)) {
      const listItems: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        listItems.push(lines[i].trim().replace(/^\d+\.\s+/, ''));
        i++;
      }
      blocks.push(
        <ol key={`block-${blockIdx++}`} className="my-2.5 space-y-1.5 pl-4 list-decimal list-outside text-[13px] sm:text-sm text-[#252923] leading-relaxed">
          {listItems.map((item, lIdx) => (
            <li key={lIdx} className="pl-1 font-normal">
              {renderInline(item)}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // 6. Regular Paragraph
    const paragraphLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith('#') &&
      !lines[i].trim().startsWith('```') &&
      !lines[i].trim().startsWith('|') &&
      !/^[-*•]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim())
    ) {
      paragraphLines.push(lines[i].trim());
      i++;
    }

    const paraText = paragraphLines.join(' ');
    if (paraText) {
      blocks.push(
        <p key={`block-${blockIdx++}`} className="text-[13px] sm:text-sm text-[#252923] leading-[1.75] my-2 font-normal">
          {renderInline(paraText)}
        </p>
      );
    }
  }

  return <div className={`space-y-1 ${className}`}>{blocks}</div>;
};

