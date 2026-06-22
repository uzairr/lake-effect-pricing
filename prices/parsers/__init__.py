from pathlib import Path



from prices.parsers.amazon import AmazonParser

from prices.parsers.ashley import AshleyParser

from prices.parsers.base import BaseParser

from prices.parsers.home_depot import HomeDepotParser

from prices.parsers.homemakers import HomemakersParser

from prices.parsers.old_brick import OldBrickParser

from prices.parsers.one_stop_bedrooms import OneStopBedroomsParser

from prices.parsers.raymour import RaymourParser

from prices.parsers.sofas_and_sectionals import SofasAndSectionalsParser

from prices.parsers.wayfair import WayfairParser



PARSERS: dict[str, type] = {

    'oldbrickfurniture.com': OldBrickParser,

    'homemakers.com': HomemakersParser,

    'sofasandsectionals.com': SofasAndSectionalsParser,

    '1stopbedrooms.com': OneStopBedroomsParser,

    'raymourflanigan.com': RaymourParser,

    'ashleyfurniture.com': AshleyParser,

    'homedepot.com': HomeDepotParser,

    'wayfair.com': WayfairParser,

    'amazon.com': AmazonParser,

}





def get_parser(site_name: str):

    parser_cls = PARSERS.get(site_name)

    if not parser_cls:

        raise ValueError(f'No parser registered for site: {site_name}')

    return parser_cls()





def registered_site_names() -> list[str]:

    return sorted(PARSERS.keys())

