import ButtonBase from "@mui/material/ButtonBase";

/** The look is "main" (one per page), "plain" or "example". */
export default function Button({ look = "plain", ...rest }) {
  return <ButtonBase disableRipple className={`button button--${look}`} {...rest} />;
}
