import React, { useEffect, useRef, useState } from 'react';

type Props = Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'> & {
  value: number | string | null | undefined;
  onChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
};

/**
 * A number box you can type in. Clearing it or typing a partial value (e.g. "1" on the way to "12")
 * no longer snaps to the minimum. The text is kept while you type; a value inside the allowed range
 * is passed to onChange as you go, and the value is clamped to min/max when you leave the box.
 */
export const NumberInput: React.FC<Props> = ({ value, onChange, min, max, ...rest }) => {
  const ref = useRef<HTMLInputElement>(null);
  const [text, setText] = useState(value == null ? '' : String(value));

  // Follow outside changes (e.g. a saved value loading) while the box is not being typed in.
  useEffect(() => {
    if (document.activeElement !== ref.current) setText(value == null ? '' : String(value));
  }, [value]);

  const inRange = (n: number) => (min == null || n >= Number(min)) && (max == null || n <= Number(max));
  const emit = (v: string) => onChange({ target: { value: v } } as unknown as React.ChangeEvent<HTMLInputElement>);

  return (
    <input
      {...rest}
      ref={ref}
      type="number"
      min={min}
      max={max}
      value={text}
      onChange={(e) => {
        const raw = e.target.value;
        setText(raw);
        const n = Number(raw);
        if (raw !== '' && !Number.isNaN(n) && inRange(n)) emit(raw);
      }}
      onBlur={(e) => {
        let n = Number(text);
        if (text === '' || Number.isNaN(n)) n = min == null ? 0 : Number(min);
        if (min != null) n = Math.max(Number(min), n);
        if (max != null) n = Math.min(Number(max), n);
        setText(String(n));
        emit(String(n));
        rest.onBlur?.(e);
      }}
    />
  );
};
