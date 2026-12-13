// Reuse compositor tiles during a wheel gesture, then commit the exact SVG
// matrix. A slow frame must not settle the camera between two queued inputs.
// No graph, embedded fonts or session readings are copied into a bitmap.
const cameraPreview=(()=>{
  let timer=0,frame=0;
  function cancelSettle(){
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    timer=frame=0;
  }
  function settle(){
    frame=requestAnimationFrame(()=>{
      timer=setTimeout(()=>{
        frame=requestAnimationFrame(()=>{
          if(!wheelFrame&&!pan&&!cameraFrame)transform();
        });
      },120);
    });
  }
  return {cancelSettle,settle};
})();
