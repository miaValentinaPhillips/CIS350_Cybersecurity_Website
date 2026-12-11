
/**
 * Reads JSON from an endpoint or posts JSON with the page's CSRF token.
 *
 * @param {string} url Endpoint on this site.
 * @param {Object=} payload Data for a POST. Omit for a GET.
 * @return {!Promise<Object|Array>} The server response.
 * @throws {Error} If the session expires or the request fails.
 */
async function trainingRequest(url, payload) {
  const options = {
    headers: {
      'Accept': 'application/json',
    },
  };

  if (payload !== undefined) {
    const csrfToken = document.querySelector(
        'meta[name="csrf-token"]');

    if (!csrfToken?.content) {
      throw new Error(
          'Security token is missing. Refresh the page and try again.');
    }

    options.method = 'POST';
    options.headers['Content-Type'] = 'application/json';
    options.headers['X-CSRFToken'] = csrfToken.content;
    options.body = JSON.stringify(payload);
  }

  const response = await fetch(url, options);

  if (response.redirected || response.status === 401) {
    throw new Error(
        'Your session may have expired. Please sign in again.');
  }

  if (response.status === 403) {
    throw new Error(
        'You do not have permission to access this training.');
  }

  const contentType = response.headers.get('content-type');

  if (!contentType?.includes('application/json')) {
    throw new Error(
        'Unable to confirm the request. Refresh the page and try again.');
  }

  const data = await response.json();

  if (!response.ok) {
    throw new Error(
        data.error || 'The request could not be completed.');
  }

  return data;
}
