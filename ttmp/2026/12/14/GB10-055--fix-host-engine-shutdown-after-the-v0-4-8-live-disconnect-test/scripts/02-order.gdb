set print thread-events off
set print frame-arguments none
set $records = 0
break crates/vk/src/pipe.rs:28
commands
silent
set $records = $records + 1
printf "FREE_RECORD count=%d\n", $records
continue
end
break crates/vk/src/device.rs:425
commands
silent
printf "DROP_DEVICE records=%d\n", $records
continue
end
run
