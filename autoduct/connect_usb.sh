#!/bin/bash
echo "Menyiapkan Port Forwarding USB (ADB Reverse)..."
adb reverse tcp:5050 tcp:5050

if [ $? -eq 0 ]; then
    echo "Port Forwarding berhasil! HP sekarang bisa mengakses localhost:5050 di PC."
else
    echo "Gagal melakukan port forwarding. Pastikan HP terhubung via USB dan USB Debugging aktif."
fi
