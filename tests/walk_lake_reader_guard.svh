// A separate producer clock keeps acquiring real walking pin rows while
// the stationary instrument works. Stop at the next geometry fence even
// if an artificially late matcher would overrun the entire guard. The
// measurement clock starts at E for an MY, or at first output for T/Y.
integer source_extra=0, source_peak=0, source_max=0;
longint source_wait=0;
initial begin
    if(!$value$plusargs("source_extra=%d",source_extra)) source_extra=0;
    if(source_extra<0) $fatal(1,"invalid source latency");
end
task automatic buffer_reader;
    integer cut,send_t,stop_t;
    longint result_at,first_due,late;
    reg returned,launching;
    begin
        if(reader_fill || row_ready || !source_ready) $fatal(1,"bad station entry");
        launching=kind==0;
        cut=now; send_t=now;
        stop_t=now+(launching ? dut.replica[0].engine.SLOT : dut.cmd.remaining);
        first_due=due;
        result_at=due+(launching ? source_extra : PITCH*period+reader_extra);
        if(launching) source_wait=source_wait+source_extra;
        else reader_wait=reader_wait+PITCH*period+reader_extra;
        row_count=1; returned=0;
        reader_face=~late_face;
        while(!returned || reader_fill || row_valid) begin
            if(!returned) begin
                if(!source_ready || row_ready || meter_ready || now!=cut)
                    $fatal(1,"station advanced early");
                if(wall_clock+1>=result_at) begin
                    source_signs=reader_signs;
                    reader_face=late_face;
                    source_valid=1; returned=1;
                end
            end else if(source_ready) $fatal(1,"station handshake repeated");

            if(!row_valid && wall_clock>=due && send_t<stop_t) begin
                pins=0;
                if(next_t==send_t) begin
                    nh=number();
                    for(idx=0;idx<nh;idx=idx+1) begin
                        k=number();
                        if(k<0 || k>=PIN_BITS || pins[k]) $fatal(1,"invalid pin");
                        pins[k]=1;
                    end
                    rows=rows-1;
                    next_t=rows>0 ? number() : 32'h7fffffff;
                end
                row_valid=1;
            end
            #1; // settle the ingress and the two handshakes before sampling
            if(delivering && row_ready) begin
                if(launching && now==cut && wall_clock-first_due>source_max)
                    source_max=wall_clock-first_due;
                if(!launching && now==cut && wall_clock-first_due>reader_max)
                    reader_max=wall_clock-first_due;
                arrival[now%(DEPTH+1)]=wall_clock;
            end
            if(row_valid && accepting) begin
                late=wall_clock-due;
                if(late>0) begin
                    stalls=stalls+1; delay_total=delay_total+late;
                    if(late>peak_delay) peak_delay=late;
                end
                send_t=send_t+1; due=wall_clock+period;
                pulse();
                row_valid=0; pins=0;
            end else pulse();
            source_valid=0; reader_face=0;
            if(launching && reader_fill>source_peak) source_peak=reader_fill;
            if(!launching && reader_fill>reader_peak) reader_peak=reader_fill;
            if(send_t-now!=reader_fill) $fatal(1,"lost physical row at %0d",now);
        end
        if(now==cut || now!=send_t || source_ready) $fatal(1,"station backlog did not drain");
        if(now==stop_t) catching_up=1;
    end
endtask
