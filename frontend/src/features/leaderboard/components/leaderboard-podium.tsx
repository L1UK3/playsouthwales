/* eslint-disable react-refresh/only-export-components */
import * as React from 'react';
import { RankBadge } from './RankBadge';

type PodiumSize = 'sm' | 'default' | 'lg';

function classNames(...values: (string | false | null | undefined)[]) {
    return values.filter(Boolean).join(' ');
}

// Types (inlined)
interface LeaderboardRanking {
    userId: string;
    userName: string | null;
    rank: number;
    value: number;
    avatarUrl?: string | null;
}

const podiumVariants = ({ size = 'default' }: { size?: PodiumSize } = {}) =>
    classNames(
        'flex items-end justify-center',
        size === 'sm'
            ? 'gap-2'
            : size === 'lg'
              ? 'gap-4 min-[993px]:gap-10'
              : 'gap-4'
    );

// Podium styles for each position
const PODIUM_CONFIG = {
    1: {
        color: 'text-amber-500',
        bg: 'bg-amber-400/20',
        bar: 'bg-amber-400',
        height: 'h-32',
        heightSm: 'h-24',
        heightLg: 'h-36 min-[993px]:h-64',
    },
    2: {
        color: 'text-slate-500',
        bg: 'bg-slate-400/20',
        bar: 'bg-slate-400',
        height: 'h-24',
        heightSm: 'h-20',
        heightLg: 'h-32 min-[993px]:h-56',
    },
    3: {
        color: 'text-amber-700',
        bg: 'bg-amber-700/20',
        bar: 'bg-amber-700',
        height: 'h-20',
        heightSm: 'h-16',
        heightLg: 'h-28 min-[993px]:h-48',
    },
} as const;

// Props
interface LeaderboardPodiumProps extends React.HTMLAttributes<HTMLDivElement> {
    size?: PodiumSize;
    /** Top 3 rankings (expects at least 1, ideally 3) */
    rankings: LeaderboardRanking[];
    /** Show value below name */
    showValue?: boolean;
    /** Show avatar */
    showAvatar?: boolean;
    /** Crown badge style variant */
    medalStyle?: 'classic' | 'modern' | 'minimal';
}

const LeaderboardPodium = ({
    className,
    size,
    rankings,
    showValue = true,
    showAvatar = true,
    medalStyle = 'classic',
    ...props
}: LeaderboardPodiumProps) => {
    const podiumOrder = [2, 1, 3]
        .map((rank) => rankings.find((ranking) => ranking.rank === rank))
        .filter(
            (ranking): ranking is LeaderboardRanking => ranking !== undefined
        );

    if (podiumOrder.length === 0) {
        return null;
    }

    const avatarSize = {
        sm: 'h-10 w-10 text-sm',
        default: 'h-14 w-14 text-lg',
        lg: 'h-16 w-16 text-xl min-[993px]:h-24 min-[993px]:w-24 min-[993px]:text-3xl',
    }[size ?? 'default'];

    const textSize = {
        sm: 'text-xs',
        default: 'text-sm',
        lg: 'text-base',
    }[size ?? 'default'];

    return (
        <div
            className={classNames(podiumVariants({ size }), className)}
            role="list"
            aria-label="Top 3 rankings"
            {...props}
        >
            {podiumOrder.map((ranking) => {
                const config = PODIUM_CONFIG[ranking.rank as 1 | 2 | 3];
                if (!config) return null;

                const displayName =
                    ranking.userName ?? `User ${ranking.userId.slice(0, 6)}`;
                const podiumHeight = {
                    sm: config.heightSm,
                    default: config.height,
                    lg: config.heightLg,
                }[size ?? 'default'];

                const itemLabel = `Rank ${ranking.rank}: ${displayName}${showValue ? `, ${ranking.value.toLocaleString()}` : ''}`;

                return (
                    <div
                        key={ranking.userId}
                        role="listitem"
                        aria-label={itemLabel}
                        className="flex min-w-0 max-w-40 flex-1 basis-0 flex-col items-center min-[993px]:h-full min-[993px]:justify-end"
                    >
                        {/* Rank badge */}
                        <div className="relative mb-2" aria-hidden="true">
                            {showAvatar && ranking.avatarUrl ? (
                                <img
                                    src={ranking.avatarUrl}
                                    alt=""
                                    className={classNames(
                                        'rounded-full object-cover',
                                        avatarSize
                                    )}
                                />
                            ) : (
                                <div
                                    className={classNames(
                                        'flex items-center justify-center rounded-full',
                                        avatarSize,
                                        config.bg
                                    )}
                                >
                                    <RankBadge position={ranking.rank} />
                                </div>
                            )}
                        </div>

                        {/* Name */}
                        <span
                            className={classNames(
                                'max-w-full text-balance break-words text-center font-medium leading-tight',
                                textSize
                            )}
                            title={displayName}
                        >
                            {displayName}
                        </span>

                        <span
                            className={classNames(
                                'mt-2 h-1.5 w-20 rounded-full',
                                config.bar
                            )}
                            aria-hidden="true"
                        />

                        {/* Value */}
                        {showValue && (
                            <span
                                className={classNames(
                                    'text-muted-foreground tabular-nums',
                                    size === 'sm' ? 'text-xs' : 'text-sm'
                                )}
                            >
                                {ranking.value.toLocaleString()}
                            </span>
                        )}

                        {/* Podium block */}
                        <div
                            aria-hidden="true"
                            className={classNames(
                                'mt-3 w-20 rounded-t-lg min-[993px]:w-28',
                                size === 'sm' && 'w-20',
                                podiumHeight,
                                config.bg,
                                medalStyle === 'modern' && 'rounded-t-xl'
                            )}
                        >
                            <div
                                className={classNames(
                                    'flex h-8 items-center justify-center font-bold',
                                    config.color
                                )}
                            >
                                {ranking.rank}
                            </div>
                        </div>
                    </div>
                );
            })}
        </div>
    );
};

export { LeaderboardPodium, podiumVariants };
export type { LeaderboardPodiumProps, LeaderboardRanking };
