// These are the two dedicated service pages linked by the school's student portal.
(() => {
    const paths = {exams:'/student/for-std/exam-arrange', grades:'/student/for-std/grade/sheet'};
    const kind = Object.keys(paths).find(k => location.pathname.replace(/\/$/,'') === paths[k]);
    if (!kind) return;
    chrome.runtime.sendMessage({action:'suat-ready'}).then(async ready=>{
        if (!ready?.ok || !ready.automatic || ready.next!==kind) return;
        const panel=document.createElement('aside');
        panel.style.cssText='position:fixed;bottom:20px;right:20px;background:#fff;color:#302720;padding:12px;border:1px solid #bcb0a0;border-radius:8px;z-index:9999';
        document.body.append(panel);
        panel.textContent='UniLife 正在读取本人选中的'+(kind==='exams'?'考试安排':'各学期成绩')+'。';
        let previous=null,result=null;
        const deadline=Date.now()+45000;
        while(Date.now()<deadline) {
            const rows=readSuatAcademic(kind,[document]);
            if(rows!==null){
                const signature=JSON.stringify(rows);
                if(previous===signature){result=rows;break;}
                previous=signature;
            } else previous=null;
            await new Promise(resolve=>setTimeout(resolve,650));
        }
        const reply=await chrome.runtime.sendMessage({action:'suat-'+kind,rows:result??{unavailable:true}});
        if(!reply?.ok){panel.textContent='本机连接已结束，请回工作台查看。';return;}
        if(paths[reply.next]) location.assign('https://jw.suat-sz.edu.cn'+paths[reply.next]);
        else panel.textContent=result===null?'未识别到此项的表格，原有数据已保留。':'本轮教务读取完成，可回工作台查看。';
    }).catch(()=>{});
})();
