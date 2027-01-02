from flask import Flask
from configparser import ConfigParser
from read_config import load_config_data
from graphql_api_example import register_graphql_example
from graphql_api import register_graphql


### Import sub-modules making up this web app:

# The site's home/login/top-level pages
# (possibly under the control of a co-hosted independent site)
from flask_modules.home.home_routing import HomeRouting

# The navigation is shared by Brain Annex and possibly other independent sites
# embedded (co-hosted) with it
from flask_modules.navigation.navigation_routing import Navigation

from flask_modules.pages.BA_pages_routing import PagesRouting
from flask_modules.api.BA_api_routing import ApiRouting

# These are an example of an independent site embedded (co-hosted) with Brain Annex.
# Comment out if not needed!
from flask_modules.sample_embedded_site.sample_pages.sample_pages_routing import SamplePagesRouting
from flask_modules.sample_embedded_site.sample_api.sample_api_routing import SampleApiRouting

# The remaining imports, below, are for the database initialization
from brainannex import GraphAccess
from app_libraries.initialize import InitializeBrainAnnex

# Plugin-related
from app_libraries.PLUGINS.plugin_manager import PluginManager
import importlib



def create_app(db=None, test=False, config_override=None) -> Flask:
    """
    Create and return a Flask object,
    upon reading in the config files (unless over-ridden by the arguments)

    :param db:              [OPTIONAL] A "GraphAccess" database object (currently only used for pytests)
    :param test:            [OPTIONAL] If True, instead of reading the config files, use the values hardwired in this function
                                (default=False)
    :param config_override: [OPTIONAL] A dictionary for passing specific values for the config variables)
                                EXAMPLE: {'MEDIA_FOLDER': 'my_test/'}

    :return:                The instantiated Flask object
    """
    # TODO: maybe merge with initialize.py ?

    app = Flask(__name__)   # The Flask object


    #Save in the "app" object various global and module-specific data, to propagate to those modules
    if test:
        # For testing, set the configuration parameters manually below
        app.config['DB_COUNT'] = 1
        app.config['DB_DEFAULT_INDEX'] = 1

        app.config['DB_HOST_1'] = ""
        app.config['DB_USERNAME_1'] = ""
        app.config['DB_PASSWORD_1'] = ""
        app.config['DB_NICKNAME_1'] = ""

        app.config['DEPLOYMENT'] = "FLASK"
        app.config['PORT_NUMBER'] = 5000

        app.config['UPLOAD_FOLDER'] = ""
        app.config['MEDIA_FOLDER'] = ""
        app.config['LOG_FOLDER'] = ""
        app.config['INTAKE_FOLDER'] = ""
        app.config['OUTTAKE_FOLDER'] = ""

        app.config['PLUGINS'] = ""

        app.config['INDEX_PDF_FILES'] = True
        app.config['BRANDING'] = "Brain Annex"

    else:
        config = ConfigParser()
        d = load_config_data(config)    # IMPORT AND VALIDATE THE CONFIGURABLE PARAMETERS
        for k, v in d.items():
            app.config[k] = v           # Store all the values in app.config


    # If applicable, over-ride any configuration value that we have so far
    if config_override:
        app.config.update(config_override)

    #print(app.config)

    #initialize_graph_db(app)

    ### INITIALIZATION of various static classes that need the database object
    #   (to avoid multiple dbase connections)
    if db is not None:
        APP_GRAPH_DBASE = db    # Use the passed value
    else:
        db_index = app.config['DB_DEFAULT_INDEX']
        print("Attempting to connect to database ", app.config[f"DB_HOST_{db_index}"])

        APP_GRAPH_DBASE = GraphAccess(host=app.config[f"DB_HOST_{db_index}"],
                                      credentials=(app.config[f"DB_USERNAME_{db_index}"], app.config[f"DB_PASSWORD_{db_index}"]))

    app.config['DATABASE'] = APP_GRAPH_DBASE


    # Define the high-level routing,
    # register all the requested plugins,
    # and specify the URL prefixes to use for the various modules
    initialize_services(app)


    # Configure the Jinja template engine embedded in Flask
    app.jinja_env.lstrip_blocks = True     # Strip tabs and spaces from the beginning of a line to the start of a block
    app.jinja_env.trim_blocks = True       # The first newline after a template tag is removed


    ### Set the secret key to some random bytes. Used to sign the cookies cryptographically
    app.secret_key = b"pqE3_t(4!x"


    # Mount GraphQL endpoints
    print("GraphQL -")
    try:
        url = register_graphql_example(app)     # For GraphQL example endpoint
        print("    Example endpoint is available at: ", url)
    except Exception as ex:
        print("    create_app(): Unable to start the example GraphQL endpoint.  Reason: ", ex)

    try:
        url = register_graphql(app)             # For schema-based GraphQL endpoint
        print("    Schema-based endpoint is available at: ", url)
    except Exception as ex:
        print("    *** WARNING ***  create_app(): Unable to start the universal GraphQL endpoint.  Reason: ", ex)


    return app



def initialize_services(app :Flask) -> None:
    """
    1) Define the high-level routing.
            Register the various "blueprints" (i.e. the various top-level modules that specify how to dispatch the URL's)
    2) Register all the requested plugins
    3) Specify the URL prefixes to use for the various modules

    :param app: An object of type "Flask"
    :return:    None
    """
    #   Note that all the classes used here are STATIC classes, that don't get initialized.
    #   ==> TODO: maybe merge with the initializations being done by the methods in InitializeBrainAnnex


    # The site's home (i.e. top-level) pages, incl. login
    HomeRouting.setup(app)

    # The navbar
    Navigation.setup(app)

    # The web app (UI for admin and Multimedia Content Management)
    PagesRouting.setup(app)

    # The web API endpoints
    ApiRouting.setup(app)

    # Examples of generic pages and web API
    SamplePagesRouting.setup(app)           # Example of UI for an embedded independent site
    SampleApiRouting.setup(app)             # Example of endpoints for an embedded independent site


    # Register all the active plugins with PluginManager
    for plugin_id in app.config["PLUGINS"]:                 # EXAMPLE of plugin_id: "timer_widget"
        assert PluginManager.is_valid_plugin_id(plugin_id), \
            f"STARTUP ERROR during parsing of the configuration files: the plugin name `{plugin_id}` " \
            f"is not a valid canonical name for a Brain Annex plugin.  " \
            f"\nCheck the names listed under PLUGINS in both your configuration files."

        # TODO: also verify that the requested plugin is actually installed!

        # Derive the canonical name of the python singleton class associated to the plugin under consideration
        class_name = PluginManager.plugin_id_to_class_name(plugin_id)     # EXAMPLE: "TimerWidget"

        module_name = f"app_libraries.PLUGINS.{plugin_id}"  # EXAMPLE: "app_libraries.PLUGINS.timer_widget"
        module = importlib.import_module(module_name)       # A python module, dynamically loaded

        plugin_class = getattr(module, class_name)          # A python class.  EXAMPLE:
                                                            #   <class 'app_libraries.PLUGINS.timer_widget.TimerWidget'>

        # Inform the PluginManager about this handler class for the plugin under consideration
        PluginManager.register(
            plugin_id=plugin_id,
            plugin_class=plugin_class
        )

    print("The following plugins got registered: ", list(PluginManager.REGISTERED_PLUGINS.keys()))
    #print(PluginManager.REGISTERED_PLUGINS)
    # It shows:  {'document': <class 'app_libraries.PLUGINS.document.Document'>,
    #             'flash_card': <class 'app_libraries.PLUGINS.flash_card.FlashCard'>,
    #              etc}

    #print("PLUGIN TEST: ", PluginManager.REGISTERED_PLUGINS["document"].default_folder())
    # Invoke a method of one of the plugin classes
    # It shows: "documents"


    InitializeBrainAnnex.set_dbase(app.config['DATABASE'])
    InitializeBrainAnnex.set_folders(app.config['MEDIA_FOLDER'], app.config['LOG_FOLDER'])  # This assumes the plugins were registered
