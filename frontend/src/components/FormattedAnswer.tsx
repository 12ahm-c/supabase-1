import type { ReactNode } from 'react';

function inline(text: string, keyPrefix: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g).filter(Boolean);
  return parts.map((part, index) => {
    const key = `${keyPrefix}-${index}`;
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={key}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('`') && part.endsWith('`')) return <code key={key}>{part.slice(1, -1)}</code>;
    if (part.startsWith('*') && part.endsWith('*')) return <em key={key}>{part.slice(1, -1)}</em>;
    return part;
  });
}

export function FormattedAnswer({ text }: { text: string }) {
  const lines = text.replace(/\r/g, '').split('\n');
  const blocks: ReactNode[] = [];
  let paragraph: string[] = [];
  let list: string[] = [];
  let listType: 'ul' | 'ol' | null = null;
  const flushParagraph = () => {
    if (paragraph.length) blocks.push(<p key={`p-${blocks.length}`}>{inline(paragraph.join(' '), `p-${blocks.length}`)}</p>);
    paragraph = [];
  };
  const flushList = () => {
    if (!listType || !list.length) { list = []; listType = null; return; }
    const List = listType;
    blocks.push(<List key={`list-${blocks.length}`}>{list.map((item, index) => <li key={`${blocks.length}-${index}`}>{inline(item, `li-${blocks.length}-${index}`)}</li>)}</List>);
    list = []; listType = null;
  };

  lines.forEach((line, index) => {
    const value = line.trim();
    if (!value) { flushParagraph(); flushList(); return; }
    const heading = value.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph(); flushList();
      const title = inline(heading[2], `heading-${index}`);
      if (heading[1].length === 1) blocks.push(<h3 key={`h-${index}`}>{title}</h3>);
      else if (heading[1].length === 2) blocks.push(<h4 key={`h-${index}`}>{title}</h4>);
      else blocks.push(<h5 key={`h-${index}`}>{title}</h5>);
      return;
    }
    const bullet = value.match(/^[-*\u2022]\s+(.+)$/);
    const numbered = value.match(/^\d+[.)]\s+(.+)$/);
    const nextType = bullet ? 'ul' : numbered ? 'ol' : null;
    if (nextType) {
      flushParagraph();
      if (listType && listType !== nextType) flushList();
      listType = nextType;
      list.push((bullet ?? numbered)![1]);
      return;
    }
    flushList();
    if (value.startsWith('> ')) {
      flushParagraph();
      blocks.push(<blockquote key={`quote-${index}`}>{inline(value.slice(2), `quote-${index}`)}</blockquote>);
      return;
    }
    paragraph.push(value);
  });
  flushParagraph(); flushList();
  return <div className="formatted-answer">{blocks}</div>;
}
