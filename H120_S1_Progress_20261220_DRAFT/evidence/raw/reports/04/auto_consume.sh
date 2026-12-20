#!/bin/bash
W="$(cat /tmp/rescue034_workdir.txt)"
PY=/usrdata/EnzymeCAGE_envs/enzymecage_py312/bin/python
C=/usrdata/EnzymeCAGE_data/coordination_handoffs/H120_M5_20261217/UPDATE_20261218/STAGED24_20261218
while true; do
    # count ready vs done
    READY=$(find "$C/02/ready" -name '*.json' 2>/dev/null | wc -l)
    DONE=$(find "$W/results" -name 'answer_v2.json' 2>/dev/null | wc -l)
    if [ "$READY" -gt "$DONE" ]; then
        echo "$(date -u +%FT%TZ) new ready ($READY > $DONE), running batch" >> "$W/logs/auto_consume.log"
        cd "$W" && $PY -I batch_consumer.py >> "$W/logs/auto_consume.log" 2>&1
    fi
    sleep 600
done
