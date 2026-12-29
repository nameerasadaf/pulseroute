import React from 'react';
import { Link } from 'react-router-dom';
import { getDomainStyle } from './domainStyles';

function ActionButton({ action, className }) {
  if (!action?.label) return null;
  const Icon = action.icon;

  if (action.to) {
    return (
      <Link to={action.to} className={className}>
        {Icon && <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />}
        <span>{action.label}</span>
      </Link>
    );
  }

  if (typeof action.onClick === 'function') {
    return (
      <button type="button" onClick={action.onClick} className={className}>
        {Icon && <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />}
        <span>{action.label}</span>
      </button>
    );
  }

  return null;
}

/**
 * Domain-styled empty state card with optional functional primary/secondary actions.
 * Renders no action controls if neither `to` nor `onClick` is supplied.
 */
export default function EmptyState({
  domain = 'hospital',
  icon: Icon,
  title,
  description,
  primaryAction,
  secondaryAction,
  compact = false,
  className = '',
}) {
  const ds = getDomainStyle(domain);
  const hasActions =
    (primaryAction?.label && (primaryAction.to || typeof primaryAction.onClick === 'function')) ||
    (secondaryAction?.label && (secondaryAction.to || typeof secondaryAction.onClick === 'function'));

  return (
    <div
      className={`flex flex-col items-center justify-center rounded-2xl border text-center ${ds.borderDashed} ${ds.softBgSubtle} ${
        compact ? 'px-5 py-6' : 'px-6 py-10'
      } ${className}`}
    >
      {Icon && (
        <div
          className={`flex h-11 w-11 items-center justify-center rounded-2xl bg-white shadow-soft ${ds.border} border ${ds.accentText}`}
        >
          <Icon className="h-5 w-5" aria-hidden="true" />
        </div>
      )}

      <h3 className="mt-3.5 font-display text-base font-bold text-navy-800">
        {title}
      </h3>

      {description && (
        <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-600 sm:text-sm">
          {description}
        </p>
      )}

      {hasActions && (
        <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
          <ActionButton action={primaryAction} className={`${ds.btnPrimary} text-xs`} />
          <ActionButton action={secondaryAction} className="btn-secondary text-xs" />
        </div>
      )}
    </div>
  );
}
