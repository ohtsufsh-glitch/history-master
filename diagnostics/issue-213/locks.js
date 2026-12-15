(() => {
  if (window.top !== window || !navigator.locks) return;
  const target = 'history-master-sample-v1:maintenance';
  const manager = navigator.locks;
  const request = manager.request.bind(manager);
  const query = manager.query.bind(manager);
  const now = () => performance.timeOrigin + performance.now();
  const log = (event, details = {}) => console.debug('issue213 ' + JSON.stringify({
    epochMs: now(), event, ...details,
  }));
  function observe(promise, point, requestedAt) {
    promise.then(snapshot => {
      const relevant = entries => entries.filter(lock => lock.name === target)
        .map(({name, mode, clientId}) => ({name, mode, clientId}));
      log('snapshot', {
        point, requestedAt, held: relevant(snapshot.held), pending: relevant(snapshot.pending),
      });
    }, error => log('query rejected', {point, error: error.name}));
  }
  function snapshot(point) {
    const requestedAt = now();
    observe(query(), point, requestedAt);
  }

  manager.query = function () {
    const requestedAt = now();
    const promise = query();
    observe(promise, 'existing test poll', requestedAt);
    return promise;
  };

  let hooksInstalled = false;
  let sequence = 0;
  manager.request = function (name, options, callback) {
    if (name !== target || typeof callback !== 'function') {
      return typeof options === 'function' ? request(name, options) : request(name, options, callback);
    }
    const id = ++sequence;
    const mode = options.mode || 'exclusive';
    log('request', {id, mode, ifAvailable: !!options.ifAvailable});
    const promise = request(name, options, lock => {
      log('callback', {id, mode, granted: !!lock});
      try {
        const result = callback(lock);
        if (mode === 'shared' && lock && typeof releaseAppLease === 'function') {
          const release = releaseAppLease;
          releaseAppLease = function () {
            log('releaseAppLease', {id});
            return release();
          };
          if (!hooksInstalled) {
            const wait = waitForLeaseRelease;
            waitForLeaseRelease = function (task) {
              const waiting = wait(task);
              task.then(() => log('appLeaseTask fulfilled'), error =>
                log('appLeaseTask rejected', {error: error.name}));
              return waiting;
            };
            hooksInstalled = true;
          }
        }
        return result;
      } finally {
        snapshot('callback ' + id);
      }
    });
    if (mode === 'exclusive') snapshot('exclusive request ' + id);
    promise.then(() => log('request fulfilled', {id, mode}),
      error => log('request rejected', {id, mode, error: error.name}));
    return promise;
  };
})();
