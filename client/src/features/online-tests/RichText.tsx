// Question text with maths ($...$) and pictures ([[img:N]]) shown properly. Bank text is escaped before it becomes HTML;
// only KaTeX's own output and the picture tags are inserted as markup.
import 'katex/dist/katex.min.css';
import '../qpaper/erpConfig';
import { rich, looseImages, imgTag } from '../qpaper/lib/rich';

export function RichText({ text, images = [], className = '' }: { text: string; images?: string[]; className?: string }) {
  const loose = looseImages(text || '', images);
  const html = rich(text || '', images) + (loose.length ? `<div class="mt-2 flex flex-wrap gap-2">${loose.map((s) => imgTag(s)).join('')}</div>` : '');
  return <div className={`break-words leading-relaxed [&_img]:inline-block [&_img]:max-h-56 [&_img]:max-w-full [&_img]:rounded-lg ${className}`} dangerouslySetInnerHTML={{ __html: html }} />;
}
