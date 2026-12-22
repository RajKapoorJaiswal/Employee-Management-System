export default function BrandLogo({ variant = 'light', size = 'md', showSubtitle = true, subtitle = 'Rajevo Private Limited' }) {
  const iconSizes = { sm: 'w-8 h-8', md: 'w-10 h-10', lg: 'w-12 h-12' };
  const titleColor = variant === 'dark' ? 'text-white' : 'text-slate-900';
  const subColor = variant === 'dark' ? 'text-blue-300' : 'text-slate-500';

  return (
    <div className="inline-flex items-center gap-3 select-none">
      <svg
        viewBox="0 0 64 64"
        fill="none"
        className={`${iconSizes[size] || iconSizes.md} shrink-0 drop-shadow-sm`}
        aria-hidden="true"
      >
        <rect width="64" height="64" rx="16" fill={variant === 'dark' ? '#2563EB' : '#0B162C'} />
        <rect
          x="3"
          y="3"
          width="58"
          height="58"
          rx="14"
          stroke={variant === 'dark' ? '#93C5FD' : '#3B82F6'}
          strokeOpacity="0.45"
          strokeWidth="2"
        />
        <circle cx="32" cy="20" r="6.5" fill={variant === 'dark' ? '#FFFFFF' : '#3B82F6'} />
        <circle cx="18" cy="26" r="5" fill="#93C5FD" />
        <circle cx="46" cy="26" r="5" fill="#93C5FD" />
        <path d="M19 46c0-7.2 5.8-13 13-13s13 5.8 13 13" stroke="#FFFFFF" strokeWidth="4.5" strokeLinecap="round" />
        <path d="M11 45c0-4.8 3.2-8.7 7.6-9.7" stroke="#BFDBFE" strokeWidth="3.5" strokeLinecap="round" />
        <path d="M53 45c0-4.8-3.2-8.7-7.6-9.7" stroke="#BFDBFE" strokeWidth="3.5" strokeLinecap="round" />
      </svg>
      <div className="min-w-0">
        <p className={`font-extrabold tracking-tight leading-tight truncate ${size === 'lg' ? 'text-xl' : 'text-sm'} ${titleColor}`}>
          Rajevo PeopleHub
        </p>
        {showSubtitle && (
          <p className={`text-[11px] font-medium truncate ${subColor}`}>{subtitle}</p>
        )}
      </div>
    </div>
  );
}
