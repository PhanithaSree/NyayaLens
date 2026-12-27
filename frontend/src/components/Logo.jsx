import "./logo.css";

/** A decoration: the name next to it says the same. */
export default function Logo({ size = 34 }) {
  return (
    <svg
      className="logo"
      width={size}
      height={size}
      viewBox="0 0 48 48"
      aria-hidden="true"
      focusable="false"
    >
      <circle cx="21" cy="21" r="17" strokeWidth="3" />
      <path d="M34 34L44 44" strokeWidth="5" />
      <path d="M21 11V30M16 30H26" strokeWidth="2.2" />
      <g className="logo__beam">
        <path d="M11 15H31" strokeWidth="2.2" />
        <g className="logo__pan logo__pan--left">
          <path d="M11 15L7.5 23H14.5Z" strokeWidth="1.6" />
          <path className="logo__bowl" d="M7.5 23a3.5 3.5 0 0 0 7 0Z" />
        </g>
        <g className="logo__pan logo__pan--right">
          <path d="M31 15L27.5 23H34.5Z" strokeWidth="1.6" />
          <path className="logo__bowl" d="M27.5 23a3.5 3.5 0 0 0 7 0Z" />
        </g>
      </g>
    </svg>
  );
}
