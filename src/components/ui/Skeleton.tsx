import React from 'react';
import { cn } from '../../utils/cn';

export interface SkeletonProps extends React.HTMLAttributes<HTMLDivElement> {
  rounded?: 'sm' | 'md' | 'lg' | 'xl' | 'full';
}

const roundedMap = {
  sm: 'rounded-sm',
  md: 'rounded-md',
  lg: 'rounded-lg',
  xl: 'rounded-xl',
  full: 'rounded-full',
};

export function Skeleton({ className, rounded = 'md', ...props }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        'skeleton-shimmer',
        roundedMap[rounded],
        className
      )}
      {...props}
    />
  );
}

function SkeletonWrapper({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      role="status"
      aria-busy="true"
      aria-live="polite"
      className={cn('space-y-6 pb-12', className)}
    >
      <span className="sr-only">Memuat halaman...</span>
      {children}
    </div>
  );
}

function PageHeaderSkeleton({ actionsCount = 0 }: { actionsCount?: number }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
      <div className="space-y-2">
        <Skeleton className="h-7 w-52" />
        <Skeleton className="h-3.5 w-80 max-w-full" />
      </div>
      {actionsCount > 0 && (
        <div className="flex items-center gap-2 shrink-0">
          {Array.from({ length: actionsCount }).map((_, i) => (
            <Skeleton key={i} className="h-9 w-28" />
          ))}
        </div>
      )}
    </div>
  );
}

function NoticeBannerSkeleton() {
  return (
    <div className="rounded-xl border border-app-border bg-app-card p-4 flex items-start gap-3">
      <Skeleton className="w-5 h-5 shrink-0" rounded="full" />
      <div className="space-y-2 flex-1">
        <Skeleton className="h-3.5 w-48" />
        <Skeleton className="h-3 w-full max-w-2xl" />
      </div>
    </div>
  );
}

function StatCardsSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {Array.from({ length: count }).map((_, i) => (
        <div
          key={i}
          className="rounded-xl border border-app-border bg-app-card p-4 sm:p-5 flex items-center justify-between gap-3"
        >
          <div className="space-y-2 flex-1">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-7 w-16" />
            <Skeleton className="h-2.5 w-28" />
          </div>
          <Skeleton className="w-11 h-11 shrink-0" rounded="xl" />
        </div>
      ))}
    </div>
  );
}

function TableSkeleton({ rows = 6, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="rounded-xl border border-app-border bg-app-card overflow-hidden">
      <div className="p-4 sm:p-5 border-b border-app-border flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="space-y-2">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-3 w-72 max-w-full" />
        </div>
        <Skeleton className="h-8 w-44" />
      </div>
      <div className="p-4 space-y-3">
        {/* Table header */}
        <div
          className="grid gap-3 pb-2 border-b border-app-border"
          style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
        >
          {Array.from({ length: cols }).map((_, c) => (
            <Skeleton key={c} className="h-3 w-3/4" />
          ))}
        </div>
        {/* Table rows */}
        {Array.from({ length: rows }).map((_, r) => (
          <div
            key={r}
            className="grid gap-3 py-2 items-center"
            style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
          >
            {Array.from({ length: cols }).map((_, c) => (
              <Skeleton
                key={c}
                className={cn(
                  'h-3.5',
                  c === 0 ? 'w-11/12' : c === cols - 1 ? 'w-16' : 'w-4/5'
                )}
              />
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function DashboardPageSkeleton() {
  return (
    <SkeletonWrapper>
      <PageHeaderSkeleton actionsCount={2} />
      <NoticeBannerSkeleton />

      {/* Last Analyzed Repo Card */}
      <div className="rounded-xl border border-app-border bg-app-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <Skeleton className="w-11 h-11 shrink-0" rounded="xl" />
          <div className="space-y-2">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-3 w-64 max-w-full" />
          </div>
        </div>
        <Skeleton className="h-9 w-36 shrink-0" />
      </div>

      <StatCardsSkeleton count={4} />

      {/* Heatmap & Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-app-border bg-app-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <Skeleton className="h-4 w-44" />
            <Skeleton className="h-3 w-24" />
          </div>
          <Skeleton className="h-44 w-full" rounded="lg" />
        </div>
        <div className="lg:col-span-1 rounded-xl border border-app-border bg-app-card p-5 space-y-4">
          <Skeleton className="h-4 w-36" />
          <div className="flex items-center justify-center py-4">
            <Skeleton className="w-36 h-36" rounded="full" />
          </div>
          <div className="flex justify-center gap-4">
            <Skeleton className="h-3 w-20" />
            <Skeleton className="h-3 w-20" />
          </div>
        </div>
      </div>

      <TableSkeleton rows={4} cols={5} />
    </SkeletonWrapper>
  );
}

export function RepositoriesListPageSkeleton() {
  return (
    <SkeletonWrapper>
      <PageHeaderSkeleton actionsCount={1} />
      <NoticeBannerSkeleton />

      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <Skeleton className="h-9 w-full sm:w-80" />
        <Skeleton className="h-3.5 w-40" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className="rounded-xl border border-app-border bg-app-card p-5 space-y-4"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <Skeleton className="w-10 h-10 shrink-0" rounded="lg" />
                <div className="space-y-1.5">
                  <Skeleton className="h-4 w-40" />
                  <Skeleton className="h-3 w-52 max-w-full" />
                </div>
              </div>
              <Skeleton className="h-5 w-16" rounded="full" />
            </div>
            <div className="grid grid-cols-3 gap-3 pt-1">
              <Skeleton className="h-12 w-full" rounded="lg" />
              <Skeleton className="h-12 w-full" rounded="lg" />
              <Skeleton className="h-12 w-full" rounded="lg" />
            </div>
            <div className="flex items-center justify-between pt-2 border-t border-app-border">
              <Skeleton className="h-3 w-28" />
              <Skeleton className="h-8 w-28" />
            </div>
          </div>
        ))}
      </div>
    </SkeletonWrapper>
  );
}

export function RepositoryDetailPageSkeleton() {
  return (
    <SkeletonWrapper>
      <PageHeaderSkeleton actionsCount={1} />
      <StatCardsSkeleton count={4} />
      <Skeleton className="h-10 w-full" rounded="md" />
      <TableSkeleton rows={7} cols={6} />
    </SkeletonWrapper>
  );
}

export function ContributorsListPageSkeleton() {
  return (
    <SkeletonWrapper>
      <PageHeaderSkeleton actionsCount={2} />
      <StatCardsSkeleton count={4} />

      {/* Filter toolbar */}
      <div className="rounded-xl border border-app-border bg-app-card p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
        <Skeleton className="h-9 w-full md:w-72" />
        <div className="flex items-center gap-2">
          <Skeleton className="h-9 w-40" />
          <Skeleton className="h-9 w-36" />
          <Skeleton className="h-9 w-20" />
        </div>
      </div>

      {/* Contributor cards grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {Array.from({ length: 6 }).map((_, i) => (
          <div
            key={i}
            className="rounded-xl border border-app-border bg-app-card p-5 space-y-4"
          >
            <div className="flex items-center gap-3">
              <Skeleton className="w-11 h-11 shrink-0" rounded="xl" />
              <div className="space-y-1.5 flex-1">
                <Skeleton className="h-4 w-36" />
                <Skeleton className="h-3 w-24" />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <Skeleton className="h-12 w-full" rounded="lg" />
              <Skeleton className="h-12 w-full" rounded="lg" />
              <Skeleton className="h-12 w-full" rounded="lg" />
            </div>
            <Skeleton className="h-2 w-full" rounded="full" />
            <div className="flex items-center justify-between pt-2 border-t border-app-border">
              <Skeleton className="h-3 w-24" />
              <Skeleton className="h-8 w-32" />
            </div>
          </div>
        ))}
      </div>
    </SkeletonWrapper>
  );
}

export function ContributorDetailPageSkeleton() {
  return (
    <SkeletonWrapper>
      {/* Sub-navigation bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Skeleton className="h-7 w-36" />
          <Skeleton className="h-3.5 w-24" />
          <Skeleton className="h-3.5 w-32" />
        </div>
        <div className="flex items-center gap-2">
          <Skeleton className="h-8 w-28" />
          <Skeleton className="h-8 w-28" />
        </div>
      </div>

      {/* Profile Header Card */}
      <div className="rounded-xl border border-app-border bg-app-card p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-5">
        <div className="flex items-center gap-4">
          <Skeleton className="w-16 h-16 shrink-0" rounded="xl" />
          <div className="space-y-2">
            <Skeleton className="h-6 w-52" />
            <Skeleton className="h-3.5 w-72 max-w-full" />
            <Skeleton className="h-3 w-56 max-w-full" />
          </div>
        </div>
        <Skeleton className="h-14 w-56 max-w-full" rounded="lg" />
      </div>

      <NoticeBannerSkeleton />
      <StatCardsSkeleton count={4} />

      {/* Activity Chart */}
      <div className="rounded-xl border border-app-border bg-app-card p-5 space-y-4">
        <div className="flex items-center justify-between">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-3 w-28" />
        </div>
        <Skeleton className="h-52 w-full" rounded="lg" />
      </div>

      <TableSkeleton rows={6} cols={5} />
    </SkeletonWrapper>
  );
}

export function CommitsListPageSkeleton() {
  return (
    <SkeletonWrapper>
      <div className="space-y-2">
        <Skeleton className="h-7 w-56" />
        <Skeleton className="h-3.5 w-96 max-w-full" />
      </div>

      {/* Filter & Export bar */}
      <div className="rounded-xl border border-app-border bg-app-card p-4 space-y-3">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <Skeleton className="h-9 w-full md:w-64" />
          <div className="flex items-center gap-2">
            <Skeleton className="h-9 w-28" />
            <Skeleton className="h-9 w-28" />
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
        </div>
      </div>

      <TableSkeleton rows={8} cols={6} />
    </SkeletonWrapper>
  );
}

export function CommitDetailPageSkeleton() {
  return (
    <SkeletonWrapper className="max-w-5xl">
      {/* Commit Header Card */}
      <div className="space-y-3">
        <Skeleton className="h-7 w-40" />
        <div className="rounded-xl border border-app-border bg-app-card p-5 sm:p-6 space-y-4">
          <Skeleton className="h-6 w-3/4" />
          <div className="flex flex-wrap gap-3">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-4 w-36" />
            <Skeleton className="h-4 w-32" />
          </div>
        </div>
      </div>

      <NoticeBannerSkeleton />
      <StatCardsSkeleton count={4} />

      {/* Prediction Card */}
      <div className="rounded-xl border border-app-border bg-app-card p-5 sm:p-6 space-y-4">
        <div className="flex items-center justify-between">
          <Skeleton className="h-5 w-52" />
          <Skeleton className="h-7 w-24" rounded="full" />
        </div>
        <Skeleton className="h-3.5 w-full max-w-xl" />
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
          <Skeleton className="h-16 w-full" rounded="lg" />
          <Skeleton className="h-16 w-full" rounded="lg" />
          <Skeleton className="h-16 w-full" rounded="lg" />
        </div>
      </div>

      <TableSkeleton rows={5} cols={4} />
    </SkeletonWrapper>
  );
}

export function HistoryPageSkeleton() {
  return (
    <SkeletonWrapper>
      <StatCardsSkeleton count={4} />
      <TableSkeleton rows={6} cols={6} />
    </SkeletonWrapper>
  );
}
