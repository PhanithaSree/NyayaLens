import "./layout.css";
import Logo from "./Logo";

export default function TopBar() {
  return (
    <header className="top-bar">
      <div className="wrap top-bar__row">
        <a className="top-bar__name" href="#top">
          <Logo size={34} />
          NyayaLens
        </a>
        <span className="top-bar__notice">Research assistant, not legal advice</span>
      </div>
    </header>
  );
}
