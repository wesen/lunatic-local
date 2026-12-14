#!/bin/bash
set -u
date -u
nvidia-smi --query-gpu=timestamp,name,temperature.gpu,clocks.current.sm,clocks.current.memory,power.draw,utilization.gpu,utilization.memory --format=csv
nvidia-smi --query-compute-apps=pid,used_memory --format=csv
cat /proc/loadavg
head -1 /proc/stat
grep -E '^(MemFree|MemAvailable|Cached|SwapFree):' /proc/meminfo
ls -d /sys/class/devfreq/* 2>/dev/null
date -u
