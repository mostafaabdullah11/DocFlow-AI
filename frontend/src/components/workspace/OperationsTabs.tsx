
import { useUiText } from "../../context/LanguageContext";
import { Link } from "react-router-dom";

import Icon from "../common/Icon";
import type { IconName } from "../common/Icon";

export type OperationsTabItem = {
  id: string;
  label: string;
  icon: IconName;
  to?: string;
};

type Props = {
  items: OperationsTabItem[];
  active: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  label: string;
};

export default function OperationsTabs({
  items,
  active,
  onChange,
  disabled = false,
  label,
}: Props) {
  const uiText = useUiText();
  return (
    <nav className="operations-tabs" aria-label={uiText(label)}>

      {items.map(item =>
        item.to ? (
          <Link
            key={item.id}
            to={item.to}
          >
            <Icon name={item.icon} size={17} />
            <span>{uiText(item.label)}</span>
          </Link>
        ) : (
          <button
            key={item.id}
            type="button"
            aria-pressed={active === item.id}
            disabled={disabled}
            onClick={() => onChange(item.id)}
          >
            <Icon name={item.icon} size={17} />
            <span>{uiText(item.label)}</span>
          </button>
        ),
      )}

    </nav>
  );
}
