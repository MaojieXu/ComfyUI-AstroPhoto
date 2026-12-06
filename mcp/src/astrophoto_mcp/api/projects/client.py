"""Project read routes of the public catalog API."""

from ..http import PublicAPI


class ProjectAPI(PublicAPI):
    prefix = 'catalog/'
    page_error = 'AstroPhoto returned an unexpected project page'
