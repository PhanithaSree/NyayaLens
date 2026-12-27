import { Component } from "react";

// React has no hook for this, so it is the only class. A new question resets it through its key.
export default class ErrorBoundary extends Component {
  state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  render() {
    if (!this.state.broken) return this.props.children;
    return (
      <p role="alert" className="broken">
        {this.props.message}
      </p>
    );
  }
}
