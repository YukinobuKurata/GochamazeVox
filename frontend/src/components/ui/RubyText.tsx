import { parseRubySegments } from '../../utils/format';

interface RubyTextProps {
  text: string;
}

/** Renders inline ruby expressions (e.g. `|赤い花《レッドフラワー》`) as accessible HTML `<ruby>`. */
export function RubyText({ text }: RubyTextProps) {
  const segments = parseRubySegments(text);
  return (
    <>
      {segments.map((seg, idx) =>
        seg.type === 'ruby' ? (
          <ruby key={idx} className="studio-ruby" title={`読み上げ: ${seg.reading}`}>
            {seg.text}
            <rp>（</rp>
            <rt>{seg.reading}</rt>
            <rp>）</rp>
          </ruby>
        ) : (
          <span key={idx}>{seg.text}</span>
        ),
      )}
    </>
  );
}
