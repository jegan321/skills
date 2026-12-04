(() => {
  // Review comments mix Markdown with HTML disclosures and hidden metadata comments.
  const parser = window.markdownit({html: true, breaks: true});
  const allowedTags = [
    'a', 'p', 'br', 'hr', 'em', 'strong', 'b', 'i', 's', 'del', 'code', 'pre',
    'blockquote', 'ul', 'ol', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td', 'details', 'summary',
    'sub', 'sup', 'kbd', 'div', 'span', 'img', 'picture', 'source'
  ];
  window.renderCommentMarkdown = source => window.DOMPurify.sanitize(parser.render(source), {
    ALLOWED_TAGS: allowedTags,
    ALLOWED_ATTR: [
      'href', 'title', 'src', 'srcset', 'alt', 'width', 'height', 'media',
      'open', 'start', 'reversed', 'colspan', 'rowspan', 'align', 'class'
    ],
    ALLOW_DATA_ATTR: false,
    ALLOW_ARIA_ATTR: false
  });
})();
