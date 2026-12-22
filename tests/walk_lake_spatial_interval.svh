// Periodic acquisition. Waits at a full FIFO or a still-closed
// geometry fence stretch the source, and are reported as backpressure.
// At 100 clocks the intended operating point is zero such extensions.
task automatic interval;
    integer position,src_col,physical_site,skipped_hops,origin;
    longint late;
    begin
        origin=now;
        until_t=now+dut.remaining;
        if(due<0) due=wall_clock;
        else if(!catching_up && due-wall_clock<boundary_slack) boundary_slack=due-wall_clock;
        while(now<until_t) begin
            while(wall_clock<due && dut.busy) pulse();
            if(wall_clock<due) begin
                // No state machine advances while waiting in an empty
                // input interval. The uncompressed test clocks every edge.
                if(exact) while(wall_clock<due) begin
                    pulse();
                    elided=elided-1; // exclude explicit idle clocks from service
                end
                else wall_clock=due;
            end
            while(!row_ready) pulse();
            late=wall_clock-due;
            // Model time-stamped acquisition upstream of the reader
            // handshake. Replay every held row, including empty rows.
            if(catching_up && late<=0) catching_up=0;
            if(catching_up) begin
                if((late+period-1)/period>reader_peak)
                    reader_peak=(late+period-1)/period;
                if(late>reader_max) reader_max=late;
            end else if(late>0) begin
                stalls=stalls+1;
                delay_total=delay_total+late;
                if(late>peak_delay) peak_delay=late;
                due=wall_clock;
            end
            row_count=1;
`ifdef WALK_LAKE_PINS
            pins=0;
`else
            position=((probe ? origin : now)/PITCH)%7;
            hits=0;
`endif
            if(next_t==now) begin
                nh=number();
                for(idx=0;idx<nh;idx=idx+1) begin
                    k=number();
`ifdef WALK_LAKE_PINS
                    if(k<0 || k>=PIN_BITS || pins[k]) $fatal(1,"invalid pin");
                    pins[k]=1;
`else
                    if(k<0 || k>=56*N) $fatal(1,"invalid site");
                    src_col=k/(2*N)%7;
                    physical_site=k+2*N*((src_col+position)%7-src_col);
                    if(hits[physical_site]) $fatal(1,"duplicate site");
                    hits[physical_site]=1;
`endif
                end
                rows=rows-1;
                next_t=rows>0 ? number() : 32'h7fffffff;
            end else if(!catching_up && !exact && period>=2 && !dut.active && !dut.busy
`ifdef WALK_LAKE_PINS
                        && !dut.pin_pending
`endif
`ifdef WALK_LAKE_CULTIVATION_BENCH
                        && !handoff_pending
`endif
                        ) begin
                row_count=limit_rows((next_t<until_t ? next_t : until_t)-now);
                // All metadata hops still take real RTL edges. Account
                // earlier ones in their own comparison budgets.
                skipped_hops=probe ? 0 : (now%PITCH+row_count-1)/PITCH;
                wall_clock=wall_clock+(row_count-1)*period-skipped_hops;
            end
            arrival[now%(DEPTH+1)]=wall_clock;
            due=due+row_count*period;
            elided=elided+row_count-1;
            row_valid=1;
            pulse();
            row_valid=0;
`ifdef WALK_LAKE_PINS
            pins=0;
`else
            hits=0;
`endif
        end
        // A physical layer may change only after its last row commits.
        while(dut.busy) pulse();
        // A guard cannot hide any remaining delay at the next layer.
        if(catching_up) begin
            catching_up=0;
            if(wall_clock>due) begin
                late=wall_clock-due;
                stalls=stalls+1; delay_total=delay_total+late;
                if(late>peak_delay) peak_delay=late;
                due=wall_clock;
            end
        end
        if(dut.decoder.offset!==(((probe ? origin : now)/PITCH)%7))
            $fatal(1,"misplaced bank at end of interval");
    end
endtask
