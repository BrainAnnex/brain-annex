import pytest
from brainannex import GraphAccess, GraphSchema, Collections, Categories
from utilities.comparisons import compare_recordsets
from app_libraries.data_manager import DataManager
from app_libraries.media_manager import MediaManager
from app_libraries.PLUGINS.image import Image
from app_libraries.PLUGINS.plugin_manager import PluginManager



# Provide a database connection that can be used by the various tests that need it
@pytest.fixture(scope="module")
def db():
    neo_obj = GraphAccess(debug=False)
    DataManager.set_database(neo_obj)
    yield neo_obj



# ************  CREATE CATEGORY CLASS AND ROOT CATEGORY for the testing  **************

def initialize_categories(db):
    # Clear the dbase, create the Schema needed for Categories, and create a ROOT Category node;
    # return the pair (internal database ID, URI) of the new Categories ROOT node

    db.empty_dbase()

    Categories.add_to_schema()

    return Categories.create_categories_root()  # Returns a pair (int, str)





# ********************  THE ACTUAL TESTS  ********************

def test_get_records_by_link(db):
    db.empty_dbase(drop_indexes=True, drop_constraints=True)

    book_1 = db.create_node("book", {'title': 'The Double Helix', "entity_id": "biochem-1"})
    book_2 = db.create_node("book", {'title': 'Intro to Hilbert Spaces'})

    # Create new node, linked to the previous two
    person_id = db.create_node_with_relationships(labels="person",
                                      properties={"name": "Julian", "city": "Berkeley"},
                                      connections=[
                                          {"labels": "book",
                                           "key": "title", "value": "The Double Helix",
                                           "rel_name": "OWNS", "rel_dir": "OUT"},

                                          {"labels": "book",
                                           "key": "title", "value": "Intro to Hilbert Spaces",
                                           "rel_name": "OWNS", "rel_dir": "OUT"}
                                      ]
                                      )

    request_data = {"entity_id": "biochem-1", "rel_name": "OWNS", "dir": "IN"}
    result = DataManager.get_records_by_link(request_data)
    expected = [{"name": "Julian", "city": "Berkeley", '_node_labels': ['person']}]
    assert result == expected

    request_data = {"internal_id": book_2, "rel_name": "OWNS", "dir": "IN"}
    result = DataManager.get_records_by_link(request_data)
    expected = [{"_internal_id": person_id, "name": "Julian", "city": "Berkeley", '_node_labels': ['person']}]
    assert result == expected

    request_data = {"internal_id": person_id, "rel_name": "OWNS", "dir": "OUT"}
    result = DataManager.get_records_by_link(request_data)
    expected = [{'title': 'The Double Helix', 'entity_id': 'biochem-1', '_internal_id': book_1, '_node_labels': ['book']} ,
                {'title': 'Intro to Hilbert Spaces', '_internal_id': book_2, '_node_labels': ['book']}]
    assert compare_recordsets(result, expected)



def test_update_content_item(db):

    _, root_uri = initialize_categories(db)

    # Create a Content Item, and attach it to the Root Category
    GraphSchema.create_class_with_properties(name="Photo", strict=True,
                                             properties=["caption", "remarks", "entity_id"])
    Categories.add_content_at_end(category_entity_id=root_uri, item_class_name="Photo",
                                  item_properties={"caption": "beach at sunrise"}, new_entity_id="photo_1")

    # Alter the Content Item
    DataManager.update_content_item(entity_id="photo_1", class_name="Photo",
                                    update_data={"caption": "beach at sunrise"})    # No actual change
    result = GraphSchema.get_single_data_node_by_entity(entity_id="photo_1", class_name="Photo")
    assert result.get("caption") == "beach at sunrise"     # Notice the leading/trailing blanks are gone
    assert result.get("remarks") is None

    # Alter the Content Item
    DataManager.update_content_item(entity_id="photo_1", class_name="Photo",
                                    update_data={"caption": "    beach under full moon  "})
    result = GraphSchema.get_single_data_node_by_entity(entity_id="photo_1", class_name="Photo")
    assert result.get("caption") == "beach under full moon"     # Notice the leading/trailing blanks are gone
    assert result.get("remarks") is None

    # Alter again the Content Item
    DataManager.update_content_item(entity_id="photo_1", class_name="Photo",
                                    update_data={"caption": "      "})
    result = GraphSchema.get_single_data_node_by_entity(entity_id="photo_1", class_name="Photo")
    assert result.get("caption") is None        # That field is now gone altogether
    assert result.get("remarks") is None

    # Alter yet again the Content Item
    DataManager.update_content_item(entity_id="photo_1", class_name="Photo",
                                    update_data={"remarks": "3 is a charm!  ", "caption": "  beach in the late afternoon"})
    result = GraphSchema.get_single_data_node_by_entity(entity_id="photo_1", class_name="Photo")
    assert result.get("caption") == "beach in the late afternoon"
    assert result.get("remarks") == "3 is a charm!"

    with pytest.raises(Exception):
        DataManager.update_content_item(entity_id="photo_1", class_name="I_DONT_EXIST",
                                        update_data={"remarks": "this will blow up!"})



def test_switch_category(db):

    _, root_entity_id = initialize_categories(db)

    greece_entity_id = Categories.add_subcategory({"category_uri": root_entity_id, "subcategory_name": "Greece",
                                                   "subcategory_remarks": "Summer trip to Greece"})

    # Create 2 Content Items, and initially attach them to the Root Category
    GraphSchema.create_class_with_properties(name="Photo",
                                             properties=["name", "entity_id"])

    GraphSchema.create_namespace(name="PHOTOS", prefix="photo-")
    all_photo_ids = []      # internal_ids[0] will correspond to 'photo-1', etc.
    for i in range(4):
        photo_uri = GraphSchema.reserve_next_entity_id(namespace="PHOTOS")
        photo_id, _ = Categories.add_content_at_end(category_entity_id=root_entity_id, item_class_name="Photo",
                                                    item_properties={"caption": "photo_"+str(i+1)}, new_entity_id=photo_uri)
        all_photo_ids.append(photo_id)

    # Relocate the first 2 photos to the "Greece" Category
    DataManager.switch_category({"items": all_photo_ids[0:2],
                                 "from": root_entity_id, "to": greece_entity_id})

    # Verify that those 2 photos are now linked to the "Greece" Category, at the expected positions
    result = Categories.get_content_items_by_category(entity_id=greece_entity_id)

    expected = [
                    {"fields":   {'caption': 'photo_1'},
                     "metadata": {'entity_id': 'photo-1', 'pos': 0, 'class_name': 'Photo', 'internal_id': all_photo_ids[0]}
                    },
                    {"fields":   {'caption': 'photo_2'},
                     "metadata": {'entity_id': 'photo-2', 'pos': Collections.DELTA_POS, 'class_name': 'Photo', 'internal_id': all_photo_ids[1]}
                    }
               ]

    assert compare_recordsets(result, expected)


    # Separately, add a new photo to the "Greece" Category
    photo_uri = GraphSchema.reserve_next_entity_id(namespace="PHOTOS")
    assert photo_uri == "photo-5"
    photo_id, _ = Categories.add_content_at_end(category_entity_id=greece_entity_id, item_class_name="Photo",
                                                item_properties={"caption": "photo_extra"}, new_entity_id=photo_uri)
    all_photo_ids.append(photo_id)


    # Now relocate the remaining 2 photos from the Root Category to the "Greece" Category
    DataManager.switch_category({"items": all_photo_ids[2:4],
                                 "from": root_entity_id, "to": greece_entity_id})

    # Verify that those 2 photos are now linked to the "Greece" Category, at the expected positions
    result = Categories.get_content_items_by_category(entity_id=greece_entity_id)

    # Concatenate two lists
    expected += [
                    {'fields': {'caption': 'photo_extra'},
                     'metadata': {'entity_id': 'photo-5', 'pos': 2 * Collections.DELTA_POS, 'class_name': 'Photo', 'internal_id': all_photo_ids[4]}
                    },
                    {'fields': {'caption': 'photo_3'},
                     'metadata': {'entity_id': 'photo-3', 'pos': 3 * Collections.DELTA_POS, 'class_name': 'Photo', 'internal_id': all_photo_ids[2]}
                    },
                    {'fields': {'caption': 'photo_4'},
                     'metadata': {'entity_id': 'photo-4', 'pos': 4 * Collections.DELTA_POS, 'class_name': 'Photo', 'internal_id': all_photo_ids[3]}
                    }
                ]

    assert compare_recordsets(result, expected)



def test_search_for_terms(db):
    pass    # TODO

def test_search_for_word(db):
    pass    # TODO

def test_search_for_all_words(db):
    pass    # TODO



def test_extract_node_neighborhood(db):
    db.empty_dbase()

    with pytest.raises(Exception):
        DataManager.extract_node_neighborhood(node_internal_id=None, known_neighbors=[])

    # Non-existent node
    result = DataManager.extract_node_neighborhood(node_internal_id=1, known_neighbors=None)
    assert result == {'nodes': [], 'edges': []}

    with pytest.raises(Exception):
        DataManager.extract_node_neighborhood(node_internal_id=1, known_neighbors="not a list!")

    car_node = db.create_node(labels="Car", properties={"color": "white"})

    result = DataManager.extract_node_neighborhood(node_internal_id=car_node, known_neighbors=None)
    assert result == {'nodes': [], 'edges': []}

    owner_1 = db.create_attached_node(labels="Person", properties={"name": "Julian"},
                            attached_to=car_node, rel_name="OWNS", rel_dir="OUT")

    # Neighbors of the Car node
    result = DataManager.extract_node_neighborhood(node_internal_id=car_node, known_neighbors=None)
    assert result == {'nodes': [{'_node_labels': ['Person'], 'name': 'Julian', '_internal_id': owner_1, 'id': str(owner_1)}],
                      'edges': [{'name': 'OWNS', 'source': str(owner_1), 'target': str(car_node), 'id': f'{owner_1}--OWNS--{car_node}'}]}

    result = DataManager.extract_node_neighborhood(node_internal_id=car_node, known_neighbors=[owner_1])
    assert result == {'nodes': [], 'edges': []}


    # Neighbors of the owner_1 node
    result = DataManager.extract_node_neighborhood(node_internal_id=owner_1, known_neighbors=None)
    assert result == {'nodes': [{'_node_labels': ['Car'], 'color': 'white', '_internal_id': car_node, 'id': str(car_node)}],
                      'edges': [{'name': 'OWNS', 'source': str(owner_1), 'target': str(car_node), 'id': f'{owner_1}--OWNS--{car_node}'}]}

    result = DataManager.extract_node_neighborhood(node_internal_id=owner_1, known_neighbors=[car_node])
    assert result == {'nodes': [], 'edges': []}

    #TODO: more tests



def test_extract_website_title():

    result = DataManager.extract_website_title(url="google.com")
    assert "google" in result.lower()       # Subject to change - not guaranteed to work!

    """
    The following tests currently yield:
        Error
        The White House
        ChaosBook.org
        Differential Equations I
        Chaos Theory
        Nonlinear Dynamics and Chaos
    """
    """
    print(DataManager.extract_website_title(url="facebook.com"))
    print(DataManager.extract_website_title(url="https://www.whitehouse.gov"))

    test_pdf_urls = ["https://chaosbook.org/chapters/ChaosBook.pdf",
                     "www.math.toronto.edu/selick/B44.pdf",
                     "https://cdn.mises.org/Chaos%20Theory_2.pdf",
                     "https://www.biodyn.ro/course/literatura/Nonlinear_Dynamics_and_Chaos_2018_Steven_H._Strogatz.pdf"]

    for item in test_pdf_urls:
        print(DataManager.extract_website_title(url=item))

    #print(DataManager.extract_website_title(url=""))
    """



def test_get_filtered(db):
    db.empty_dbase()

    assert DataManager.get_filtered({}) == ( [] , 0 )   # The database is empty

    internal_id = db.create_node(labels="Test Label", properties={'age': 22, 'gender': 'F'})

    # No filtration
    assert DataManager.get_filtered({}) == (
                                            [{'gender': 'F', 'age': 22, '_internal_id': internal_id, '_node_labels': ["Test Label"]}]
                                            , 1
                                           )
    # Filtration by labels
    assert DataManager.get_filtered({"label": "Test Label"}) == \
           ( [{'gender': 'F', 'age': 22, '_internal_id': internal_id, '_node_labels': ["Test Label"]}] , 1 )
    assert DataManager.get_filtered({"label": "WRONG_Label"}) == ( [] , 0 )
    assert DataManager.get_filtered({"key_name": "age", "key_value": 22}) == \
           ( [{'gender': 'F', 'age': 22, '_internal_id': internal_id, '_node_labels': ["Test Label"]}] , 1 )
    assert DataManager.get_filtered({"key_name": "age", "key_value": 99}) == ( [] , 0 )
    assert DataManager.get_filtered({"label": "WRONG_Label", "key_name": "age", "key_value": 22}) == ( [] , 0 )

    with pytest.raises(Exception):
        DataManager.get_filtered(filter_dict=123)        # Not a dict

    with pytest.raises(Exception):
        DataManager.get_filtered({"mystery_key": 123})   # Bad key

    # TODO: add more tests
    #print(DataManager.get_data_nodes_by_filter({}))
