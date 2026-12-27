import "./scales.css";

const BEAM_Y = 30;

function Pan({ x, side, label }) {
  return (
    <g className={`scales__pan scales__pan--${side}`}>
      <path className="scales__thin" d={`M${x - 26} 88 L${x} ${BEAM_Y} L${x + 26} 88`} />
      <rect className="scales__paper" x={x - 11} y="72" width="14" height="17" rx="1" />
      <rect className="scales__paper scales__paper--late" x={x - 1} y="73" width="14" height="17" rx="1" />
      <path className="scales__solid" d={`M${x - 31} 88 a31 15 0 0 0 62 0 z`} />
      <text className="scales__label" x={x} y="121" textAnchor="middle">
        {label}
      </text>
    </g>
  );
}

/** Our two searches as the scales of justice. A decoration: the status text says the same. */
export default function ScalesLoader({ moving }) {
  return (
    <svg
      className={moving ? "scales scales--moving" : "scales"}
      viewBox="0 0 240 160"
      aria-hidden="true"
      focusable="false"
    >
      <path className="scales__solid" d="M117 24 h6 v116 h-6 z M88 140 h64 v7 h-64 z" />
      <g className="scales__beam">
        <path className="scales__line" d={`M42 ${BEAM_Y} H198`} />
        <Pan x={42} side="left" label="Meaning" />
        <Pan x={198} side="right" label="Exact words" />
      </g>
      <circle className="scales__solid" cx="120" cy={BEAM_Y} r="7" />
    </svg>
  );
}
